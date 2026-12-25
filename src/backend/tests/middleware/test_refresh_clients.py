"""Exercise the deployed refresh quota across two independent browser clients."""

import asyncio
from types import SimpleNamespace

import pytest
from slowapi.errors import RateLimitExceeded
from starlette.requests import Request

from app.core.config import settings
from app.middleware.rate_limit import FailOpenLimiter, client_ip, rate_limit_exceeded_handler

PROXY = "169.254.169.126"


def make_request(*forwarded, peer=PROXY):
    return Request({
        "type": "http", "method": "POST", "path": "/api/v1/auth/refresh",
        "scheme": "https", "server": ("test", 443), "client": (peer, 1234),
        "query_string": b"",
        "headers": [(b"x-forwarded-for", value.encode()) for value in forwarded],
    })


def test_trust_only_the_last_address_from_the_configured_peer(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", [PROXY])
    assert client_ip(make_request("192.0.2.1", peer="192.0.2.2")) == "192.0.2.2"
    assert client_ip(make_request("192.0.2.1", "192.0.2.2, 2001:db8::01")) == "2001:db8::1"
    assert client_ip(make_request("192.0.2.1, invalid")) == PROXY
    assert client_ip(make_request()) == PROXY
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", [])
    assert client_ip(make_request("192.0.2.1")) == PROXY


def test_refresh_limit_is_still_twenty_per_client(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_IPS", [PROXY])
    limiter = FailOpenLimiter(key_func=client_ip, storage_uri="memory://", strategy="moving-window")

    @limiter.limit("20/hour")
    async def refresh(request):
        return {}

    for i in range(20):
        limiter._check_request_limit(make_request(f"192.0.2.{i}, 198.51.100.1"), refresh, False)
        limiter._check_request_limit(make_request("198.51.100.2"), refresh, False)
    for peer in ("198.51.100.1", "198.51.100.2"):
        with pytest.raises(RateLimitExceeded):
            limiter._check_request_limit(make_request(peer), refresh, False)


def test_retry_after_is_the_time_until_the_oldest_request_leaves_the_window(monkeypatch):
    """Twenty page loads in 14 minutes must not tell the browser to wait a full hour."""
    clock = [1_000_000.0]
    monkeypatch.setattr("time.time", lambda: clock[0])
    limiter = FailOpenLimiter(key_func=client_ip, storage_uri="memory://", strategy="moving-window")

    @limiter.limit("20/hour")
    async def refresh(request):
        return {}

    def answer(at):
        clock[0] = 1_000_000.0 + at
        request = make_request(peer="198.51.100.9")
        request.scope["app"] = SimpleNamespace(state=SimpleNamespace(limiter=limiter))
        try:
            limiter._check_request_limit(request, refresh, False)
        except RateLimitExceeded as exc:
            return asyncio.run(rate_limit_exceeded_handler(request, exc))
        return None

    assert [answer(second) for second in range(0, 800, 40)] == [None] * 20
    blocked = answer(861)
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == str(3600 - 861)
    # Asking again does not extend the wait, and the slot opens when the header said.
    assert answer(3599).headers["Retry-After"] == "1"
    assert answer(3601) is None


def test_retry_after_falls_back_to_the_window_when_the_counter_is_unreadable():
    limiter = FailOpenLimiter(key_func=client_ip, storage_uri="memory://", strategy="moving-window")

    @limiter.limit("1/hour")
    async def refresh(request):
        return {}

    limiter._check_request_limit(make_request(), refresh, False)
    request = make_request()
    with pytest.raises(RateLimitExceeded) as exceeded:
        limiter._check_request_limit(request, refresh, False)
    request.scope["app"] = SimpleNamespace(state=SimpleNamespace())
    assert asyncio.run(rate_limit_exceeded_handler(request, exceeded.value)).headers["Retry-After"] == "3600"
