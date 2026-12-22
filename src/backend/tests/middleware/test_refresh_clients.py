"""Exercise the deployed refresh quota across two independent browser clients."""

import pytest
from slowapi.errors import RateLimitExceeded
from starlette.requests import Request

from app.core.config import settings
from app.middleware.rate_limit import FailOpenLimiter, client_ip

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
