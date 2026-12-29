"""Gateway-side HTTP client for standalone scaffold-rag Cloud Run service.

Architecture note on auth headers for external RAG calls:
- Cloud Run IAM proxy intercepts the ``Authorization`` header for its own
  auth.  To avoid conflict with user JWT auth (which the RAG service also
  expects in the ``Authorization`` header from ``get_current_user``), the
  Cloud Run ID token is passed via ``X-Serverless-Authorization`` (a Google-
  reserved header for identity tokens).  The original user JWT from the
  incoming Gateway request is forwarded in ``Authorization`` so that the
  RAG service's route-level ``get_current_user`` / ``require_role``
  dependencies continue to work.
- Outside Cloud Run, ``service-key`` mode signs each request instead. See
  ``app.core.service_auth``.
"""

from __future__ import annotations

import json
import time
from typing import Any

import httpx

from app.core import service_auth


class RagClientError(Exception):
    """Raised when the Gateway-to-RAG HTTP call fails."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"RAG HTTP {status_code}: {detail}")


class RagClient:
    """Reusable HTTP client for standalone scaffold-rag Cloud Run service.

    Handles ID-token acquisition (Google Cloud Run service-to-service auth),
    token caching, HTTP transport, timeouts, structured error wrapping, and
    user JWT forwarding.

    The Cloud Run ID token is sent via ``X-Serverless-Authorization``
    (not ``Authorization``) to avoid conflicting with the user JWT that
    the RAG service's ``get_current_user`` expects in ``Authorization``.
    """

    def __init__(
        self,
        service_url: str = "",
        auth_mode: str = "local-bypass",
        timeout: int = 30,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._service_url = service_url.rstrip("/")
        self._auth_mode = auth_mode
        self._timeout = timeout
        self._client = client or httpx.AsyncClient(timeout=timeout)
        # ID token cache
        self._cached_token: str | None = None
        self._token_expires_at: float = 0.0

    async def _get_id_token(self) -> str:
        """Get a valid Cloud Run ID token for the RAG service audience.

        Uses ``google.oauth2.id_token.fetch_id_token`` with the dedicated
        metadata-server endpoint (supported by all Cloud Run / GCE runtimes).

        Caches the token and refreshes only when expired.
        Does NOT log or expose the token value.
        """
        now = time.monotonic()
        # Refresh if no cache or within 5 min of expiry (safe margin)
        if self._cached_token is None or now >= self._token_expires_at - 300:
            import google.auth.transport.requests
            from google.oauth2.id_token import fetch_id_token

            auth_req = google.auth.transport.requests.Request()
            id_token = fetch_id_token(auth_req, self._service_url)
            # Google ID tokens typically last 1 hour; cache for 50 min
            self._cached_token = str(id_token)
            self._token_expires_at = now + 3000  # 50 minutes in seconds
        return self._cached_token

    async def _request_headers(
        self,
        user_jwt: str | None = None,
    ) -> dict[str, str]:
        """Build headers for the external RAG request.

        Args:
            user_jwt: The original user JWT (Bearer token) from the incoming
                Gateway request, forwarded so that the RAG service can
                validate it with ``get_current_user``.

        Returns:
            A dict of HTTP headers.  The Cloud Run ID token (if applicable)
            is placed in ``X-Serverless-Authorization``, and the user JWT
            (if provided) is placed in ``Authorization``.
        """
        headers: dict[str, str] = {}
        if self._auth_mode == "google-id-token":
            token = await self._get_id_token()
            headers["X-Serverless-Authorization"] = f"Bearer {token}"
        elif self._auth_mode not in ("local-bypass", service_auth.MODE):
            raise RagClientError(0, f"Unknown RAG auth mode: {self._auth_mode}")
        if user_jwt:
            headers["Authorization"] = f"Bearer {user_jwt}"
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        json_data: dict[str, Any] | None = None,
        user_jwt: str | None = None,
    ) -> dict[str, Any]:
        """Send an authenticated request to the standalone RAG service."""
        headers = await self._request_headers(user_jwt=user_jwt)
        url = f"{self._service_url}{path}"
        payload: dict[str, Any] = {"json": json_data}
        if self._auth_mode == service_auth.MODE:
            # Send the exact bytes that were signed.
            body = b"" if json_data is None else json.dumps(json_data).encode("utf-8")
            try:
                headers[service_auth.HEADER] = service_auth.sign(
                    method, path, body, headers.get("Authorization", ""))
            except service_auth.ServiceAuthError as exc:
                raise RagClientError(0, "RAG service keys are not available") from exc
            if json_data is not None:
                headers["Content-Type"] = "application/json"
            payload = {"content": body}
        try:
            resp = await self._client.request(method, url, headers=headers, **payload)
        except httpx.TimeoutException as exc:
            raise RagClientError(0, f"RAG request timed out after {self._timeout}s") from exc
        except httpx.RequestError as exc:
            raise RagClientError(0, f"RAG request failed: {exc}") from exc

        if resp.status_code >= 400:
            detail = resp.text[:500]
            raise RagClientError(resp.status_code, detail)
        result: dict[str, Any] = resp.json()
        return result

    async def status(
        self,
        user_jwt: str | None = None,
    ) -> dict[str, Any]:
        """Call GET /api/v1/rag/status on the standalone RAG.

        Args:
            user_jwt: Forwarded user JWT for ``get_current_user``.
        """
        return await self._request("GET", "/api/v1/rag/status", user_jwt=user_jwt)

    async def run_dry_run(
        self,
        knowledge_root: str | None = None,
        user_jwt: str | None = None,
    ) -> dict[str, Any]:
        """Call POST /api/v1/rag/ingest/dry-run on the standalone RAG.

        Args:
            knowledge_root: Optional knowledge root path override.
            user_jwt: Forwarded user JWT for ``get_current_user``.
        """
        payload: dict[str, Any] = {}
        if knowledge_root is not None:
            payload["knowledge_root"] = knowledge_root
        return await self._request(
            "POST", "/api/v1/rag/ingest/dry-run", json_data=payload, user_jwt=user_jwt,
        )

    async def run_ingest(
        self,
        knowledge_root: str | None = None,
        embedding_mode: str = "none",
        user_jwt: str | None = None,
    ) -> dict[str, Any]:
        """Call POST /api/v1/rag/ingest on the standalone RAG.

        Args:
            knowledge_root: Optional knowledge root path override.
            embedding_mode: Embedding mode ('none', 'deterministic', 'google').
            user_jwt: Forwarded user JWT for ``get_current_user``.
        """
        payload: dict[str, Any] = {
            "embedding_mode": embedding_mode,
        }
        if knowledge_root is not None:
            payload["knowledge_root"] = knowledge_root
        return await self._request(
            "POST", "/api/v1/rag/ingest", json_data=payload, user_jwt=user_jwt,
        )

    async def run_golden_eval(
        self,
        top_k: int = 5,
        max_cases: int | None = None,
        embedding_mode: str = "none",
        user_jwt: str | None = None,
    ) -> dict[str, Any]:
        """Call POST /api/v1/rag/eval/golden on the standalone RAG.

        Args:
            top_k: Number of top hits per case.
            max_cases: Maximum number of cases to evaluate.
            embedding_mode: Embedding mode ('none', 'deterministic', 'google').
            user_jwt: Forwarded user JWT for ``get_current_user``.
        """
        payload: dict[str, Any] = {
            "top_k": top_k,
            "embedding_mode": embedding_mode,
        }
        if max_cases is not None:
            payload["max_cases"] = max_cases
        return await self._request(
            "POST", "/api/v1/rag/eval/golden", json_data=payload, user_jwt=user_jwt,
        )

    async def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        intent: str | None = None,
        source_type: str | None = None,
        discipline: str | None = None,
        embedding_mode: str = "none",
        user_jwt: str | None = None,
    ) -> dict[str, Any]:
        """Call POST /api/v1/rag/search on the standalone RAG.

        Args:
            user_jwt: Forwarded user JWT for ``get_current_user``.
        """
        payload: dict[str, Any] = {
            "query": query,
            "top_k": top_k,
            "embedding_mode": embedding_mode,
        }
        if intent is not None:
            payload["intent"] = intent
        if source_type is not None:
            payload["source_type"] = source_type
        if discipline is not None:
            payload["discipline"] = discipline
        return await self._request(
            "POST", "/api/v1/rag/search", json_data=payload, user_jwt=user_jwt,
        )

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.aclose()
