"""Live frontend smoke test — verifies deployed scaffold-web-portal is serving HTML SPA.

This is a post-deploy smoke step (Track A5) that validates:
1. GET / returns 200 with HTML content (no GCS XML bucket listing)
2. GET /health returns {"status":"healthy"}
3. SPA fallback works for client-side routing

Run:   pytest scratch/test_live_frontend_smoke.py -v
Envs:  LIVE_FRONTEND_URL (set in CD workflow post-deploy-smoke job)
"""

from __future__ import annotations

import os
import re

import httpx
import pytest

FRONTEND_URL = os.environ.get("LIVE_FRONTEND_URL", "")

pytestmark = pytest.mark.skipif(
    not FRONTEND_URL,
    reason="LIVE_FRONTEND_URL not set — skipping frontend smoke tests",
)


class TestLiveFrontendSmoke:
    """Minimal smoke tests for the deployed frontend serving HTML SPA."""

    @pytest.fixture(scope="class")
    def client(self) -> httpx.Client:
        """Synchronous HTTPX client with 30s timeout."""
        return httpx.Client(base_url=FRONTEND_URL, timeout=30.0)

    def test_root_returns_html_spa(self, client: httpx.Client) -> None:
        """GET / must return HTML SPA, not GCS XML bucket listing.

        Critical failure modes detected:
        - HTTP 200 but Content-Type is application/xml (GCS static bucket listing)
        - Response body contains <ListBucketResult> (GCS XML error)
        - No <script> tags (React app not loading)
        """
        resp = client.get("/")
        assert resp.status_code == 200, (
            f"Frontend root returned HTTP {resp.status_code}, expected 200. "
            f"URL: {FRONTEND_URL}/"
        )
        content_type: str = resp.headers.get("content-type", "")
        assert "text/html" in content_type.lower(), (
            f"Frontend root returned Content-Type '{content_type}', "
            f"expected 'text/html'. This may indicate GCS bucket XML listing."
        )
        body_lower: str = resp.text.lower()
        assert "<!doctype html>" in body_lower, (
            "Frontend root response missing '<!doctype html>' declaration. "
            "Response does not appear to be a valid HTML document."
        )
        # GCS bucket XML listing indicator — must be absent
        assert "listbucketresult" not in body_lower, (
            "Frontend root response contains '<ListBucketResult>' — "
            "this is GCS bucket XML listing, not the React SPA. "
            "Ensure the bucket is configured for static website hosting."
        )
        # React SPA indicator: at least one <script> tag with src
        assert re.search(r'<script\s', resp.text), (
            "Frontend root response has no '<script' tags. "
            "React SPA does not appear to be loading. "
            "Check if the build output (dist/) contains script bundles."
        )

    @pytest.mark.xfail(
        reason="/health endpoint only available on Cloud Run nginx, not GCS static hosting. "
               "Will pass after cloud-run-web-portal merge.",
        strict=False,
    )
    def test_health_endpoint(self, client: httpx.Client) -> None:
        """GET /health must return HTTP 200 with JSON {'status':'healthy'}."""
        resp = client.get("/health")
        assert resp.status_code == 200, (
            f"Frontend /health returned HTTP {resp.status_code}, expected 200. "
            f"URL: {FRONTEND_URL}/health"
        )
        assert "application/json" in resp.headers.get("content-type", "").lower(), (
            f"Frontend /health returned Content-Type '{resp.headers.get('content-type')}', "
            f"expected 'application/json'."
        )
        data = resp.json()
        assert data.get("status") == "healthy", (
            f"Frontend /health returned status={data.get('status')!r}, "
            f"expected 'healthy'. Full response: {data}"
        )

    def test_spa_fallback_route(self, client: httpx.Client) -> None:
        """GET /nonexistent-route must return SPA HTML (client-side routing).

        Single-page applications need the web server to serve index.html for
        any unknown route so that the React router can handle the request.
        """
        resp = client.get("/this-route-does-not-exist-12345")
        assert resp.status_code == 200, (
            f"Frontend SPA fallback returned HTTP {resp.status_code}, "
            f"expected 200 for unknown routes. URL: {FRONTEND_URL}/this-route-does-not-exist-12345"
        )
        content_type: str = resp.headers.get("content-type", "")
        assert "text/html" in content_type.lower(), (
            f"Frontend SPA fallback returned Content-Type '{content_type}', "
            f"expected 'text/html'. The server is not serving index.html for unknown routes."
        )
        assert "<!doctype html>" in resp.text.lower(), (
            "Frontend SPA fallback response missing '<!doctype html>'. "
            "The server is not returning a valid HTML document for unknown routes."
        )
