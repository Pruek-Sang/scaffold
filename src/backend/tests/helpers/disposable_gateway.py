"""Non-production boundary for disposable-account HTTP scenarios."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlsplit

import requests

TEST_DOMAINS = {"throwaway.scaffold.dev", "scaffold-ci.example.com"}


def check_target(base: str, email: str) -> None:
    if not base:
        raise AssertionError("LIVE_API_URL is required for live safety checks")
    # Re-check even when the gateway object predates an environment change.
    if os.getenv("SCAFFOLD_ENV", "").strip().casefold() in {"prod", "production"}:
        raise AssertionError("SCAFFOLD_ENV forbids disposable accounts in production")
    parsed = urlsplit(base)
    host = (parsed.hostname or "").lower()
    labels = host.split(".")[0].split("-")
    approved = os.getenv("SCAFFOLD_DISPOSABLE_ORIGIN", "").strip().lower().removesuffix("/")
    if (
        parsed.scheme != "https"
        or not host.isascii()
        or not host
        or host.endswith(".")
        or not set(labels).intersection({"staging", "sandbox", "test"})
        or set(host.replace(".", "-").split("-")).intersection({"prod", "production"})
        or parsed.netloc.lower() != host
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or any(not (char.isalnum() or char in ".-") for char in host)
        or base.rstrip("/").lower() != "https://" + host
    ):
        raise AssertionError("Refusing production-like URL. Use an isolated HTTPS test gateway.")
    if not approved or approved != "https://" + host:
        raise AssertionError("Test gateway does not match the approved SCAFFOLD_DISPOSABLE_ORIGIN")
    local, _, domain = email.partition("@")
    if not local or domain not in TEST_DOMAINS or any(c.isspace() for c in email):
        raise AssertionError("Live test email must use a throwaway test domain")


class DisposableGateway:
    """Keep credentials and account creation inside the checked test origin."""

    def __init__(self, base: str, domain: str) -> None:
        self.base = base.rstrip("/")
        self.domain = domain

    def _send(self, method: str, url: str, **options: Any) -> requests.Response:
        check_target(self.base, "probe" + self.domain)
        if not url.startswith(self.base + "/"):
            raise AssertionError("Live request outside the configured test origin")
        payload = options.get("json")
        if isinstance(payload, dict) and "email" in payload:
            check_target(self.base, payload["email"])
        options["allow_redirects"] = False
        return requests.request(method, url, **options)

    def get(self, url: str, **options: Any) -> requests.Response:
        return self._send("GET", url, **options)

    def post(self, url: str, **options: Any) -> requests.Response:
        return self._send("POST", url, **options)

    def patch(self, url: str, **options: Any) -> requests.Response:
        return self._send("PATCH", url, **options)

    def delete(self, url: str, **options: Any) -> requests.Response:
        return self._send("DELETE", url, **options)
