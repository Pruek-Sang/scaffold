"""Unit tests for the Gateway RAG HTTP client (RagClient).

Tests auth header injection, error wrapping, timeout handling,
and production fail-closed behavior.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.services.rag.client import RagClient, RagClientError


@pytest.fixture
def mock_httpx_client() -> MagicMock:
    """Create a mock httpx.AsyncClient for testing."""
    mock = MagicMock(spec=httpx.AsyncClient)
    mock.request = AsyncMock()
    return mock


@pytest.fixture
def rag_client_local(mock_httpx_client: MagicMock) -> RagClient:
    """RagClient in local-bypass mode."""
    return RagClient(
        service_url="http://localhost:8080",
        auth_mode="local-bypass",
        timeout=30,
        client=mock_httpx_client,
    )


@pytest.fixture
def rag_client_id_token(mock_httpx_client: MagicMock) -> RagClient:
    """RagClient in google-id-token mode."""
    return RagClient(
        service_url="https://scaffold-rag-xxx.a.run.app",
        auth_mode="google-id-token",
        timeout=30,
        client=mock_httpx_client,
    )


class TestRagClientLocalBypass:
    """Tests for local-bypass mode — no auth headers."""

    @pytest.mark.asyncio
    async def test_local_bypass_no_auth_header(
        self, rag_client_local: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """local-bypass mode must NOT add Authorization or X-Serverless-Authorization."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {"status": "alive"}
        mock_httpx_client.request.return_value = mock_response

        result = await rag_client_local.status()

        assert result == {"status": "alive"}
        call_kwargs = mock_httpx_client.request.call_args[1]
        headers = call_kwargs.get("headers", {})
        assert "Authorization" not in headers
        assert "X-Serverless-Authorization" not in headers

    @pytest.mark.asyncio
    async def test_local_bypass_search_no_auth_header(
        self, rag_client_local: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """local-bypass search must NOT add auth headers."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {"query": "test", "hits": [], "mode": "keyword", "latency_ms": 5}
        mock_httpx_client.request.return_value = mock_response

        result = await rag_client_local.search("test query")

        assert result["query"] == "test"
        call_kwargs = mock_httpx_client.request.call_args[1]
        headers = call_kwargs.get("headers", {})
        assert "Authorization" not in headers
        assert "X-Serverless-Authorization" not in headers


class TestRagClientGoogleIdToken:
    """Tests for google-id-token mode — X-Serverless-Authorization header."""

    @pytest.mark.asyncio
    async def test_google_id_token_uses_x_serverless_auth(
        self, rag_client_id_token: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """google-id-token mode must add Bearer token in X-Serverless-Authorization."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {"source_count": 5, "chunk_count": 100}
        mock_httpx_client.request.return_value = mock_response

        with patch.object(rag_client_id_token, "_get_id_token", new=AsyncMock(return_value="fake-id-token")):
            result = await rag_client_id_token.status()

        assert result["source_count"] == 5
        call_kwargs = mock_httpx_client.request.call_args[1]
        headers = call_kwargs.get("headers", {})
        # Cloud Run ID token must be in X-Serverless-Authorization
        assert headers.get("X-Serverless-Authorization") == "Bearer fake-id-token"
        # Authorization must NOT be set (user JWT not provided)
        assert "Authorization" not in headers

    @pytest.mark.asyncio
    async def test_google_id_token_with_user_jwt(
        self, rag_client_id_token: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """When user_jwt is provided, Authorization header is set separately."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {"status": "ok"}
        mock_httpx_client.request.return_value = mock_response

        with patch.object(rag_client_id_token, "_get_id_token", new=AsyncMock(return_value="cloud-run-token")):
            await rag_client_id_token.status(user_jwt="user-jwt-value")

        call_kwargs = mock_httpx_client.request.call_args[1]
        headers = call_kwargs.get("headers", {})
        # Cloud Run IAM token goes to X-Serverless-Authorization
        assert headers.get("X-Serverless-Authorization") == "Bearer cloud-run-token"
        # User JWT stays in Authorization for get_current_user
        assert headers.get("Authorization") == "Bearer user-jwt-value"

    @pytest.mark.asyncio
    async def test_id_token_caching(
        self, rag_client_id_token: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """_get_id_token internal fetch is called once; second call uses cache.

        Patches ``google.oauth2.id_token.fetch_id_token`` at the module level
        (the same path that ``_get_id_token`` imports) and verifies the
        cached token is returned on the second call without hitting the
        mocked fetch again.
        """
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {"status": "ok"}
        mock_httpx_client.request.return_value = mock_response

        with patch(
            "google.oauth2.id_token.fetch_id_token",
            return_value="cached-token",
        ) as mock_fetch:
            # First call — should call fetch_id_token
            await rag_client_id_token.status()
            assert mock_fetch.call_count == 1, (
                f"Expected 1 fetch_id_token call, got {mock_fetch.call_count}"
            )

            # Second call — should use cached token, NOT call fetch_id_token again
            await rag_client_id_token.status()
            assert mock_fetch.call_count == 1, (
                f"fetch_id_token called again on second request — cache miss: "
                f"{mock_fetch.call_count} calls"
            )

        # Two HTTP requests (status), one auth fetch (cached)
        assert mock_httpx_client.request.call_count == 2

    @pytest.mark.asyncio
    async def test_id_token_cached_between_status_and_search(
        self, rag_client_id_token: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """ID token is shared across status() and search() calls (same RagClient).

        Verifies that ``fetch_id_token`` is called only once despite two
        different API methods being invoked, proving the cache persists
        across the RagClient instance.
        """
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {"status": "ok"}
        mock_httpx_client.request.return_value = mock_response

        with patch(
            "google.oauth2.id_token.fetch_id_token",
            return_value="shared-token",
        ) as mock_fetch:
            await rag_client_id_token.status()
            await rag_client_id_token.search("test")

        # fetch_id_token should be called only once (cached after first call)
        assert mock_fetch.call_count == 1, (
            f"Expected 1 call to fetch_id_token (cached), got {mock_fetch.call_count}"
        )


class TestRagClientErrorWrapping:
    """Tests for structured error wrapping."""

    @pytest.mark.asyncio
    async def test_error_wrapping_4xx(
        self, rag_client_local: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """HTTP 4xx/5xx response must raise RagClientError."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 500
        mock_response.text = "Internal Server Error"
        mock_httpx_client.request.return_value = mock_response

        with pytest.raises(RagClientError) as exc_info:
            await rag_client_local.status()

        assert exc_info.value.status_code == 500
        assert "Internal Server Error" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_error_wrapping_timeout(
        self, rag_client_local: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """HTTP timeout must raise RagClientError with status_code 0."""
        mock_httpx_client.request.side_effect = httpx.TimeoutException(
            "Connection timed out", request=MagicMock()
        )

        with pytest.raises(RagClientError) as exc_info:
            await rag_client_local.status()

        assert exc_info.value.status_code == 0
        assert "timed out" in str(exc_info.value).lower()

    @pytest.mark.asyncio
    async def test_error_wrapping_request_error(
        self, rag_client_local: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """Network error must raise RagClientError with status_code 0."""
        mock_httpx_client.request.side_effect = httpx.RequestError(
            "Connection refused", request=MagicMock()
        )

        with pytest.raises(RagClientError) as exc_info:
            await rag_client_local.status()

        assert exc_info.value.status_code == 0

    @pytest.mark.asyncio
    async def test_response_body_truncated(
        self, rag_client_local: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """Error detail must be truncated to 500 chars."""
        long_body = "x" * 1000
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 400
        mock_response.text = long_body
        mock_httpx_client.request.return_value = mock_response

        with pytest.raises(RagClientError) as exc_info:
            await rag_client_local.status()

        assert len(exc_info.value.detail) == 500


class TestRagClientSearchParams:
    """Tests for search parameter construction."""

    @pytest.mark.asyncio
    async def test_search_with_optional_params(
        self, rag_client_local: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """Search with intent and discipline must pass them in payload."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {"query": "test", "hits": [], "mode": "keyword", "latency_ms": 5}
        mock_httpx_client.request.return_value = mock_response

        await rag_client_local.search(
            "test query",
            top_k=10,
            intent="brief_mapping",
            source_type="pdf",
            discipline="structural",
        )

        call_kwargs = mock_httpx_client.request.call_args[1]
        json_data = call_kwargs.get("json", {})
        assert json_data["query"] == "test query"
        assert json_data["top_k"] == 10
        assert json_data["intent"] == "brief_mapping"
        assert json_data["source_type"] == "pdf"
        assert json_data["discipline"] == "structural"
        assert json_data["embedding_mode"] == "none"


class TestRagClientUserJwtForwarding:
    """Tests for user JWT forwarding through external RAG calls."""

    @pytest.mark.asyncio
    async def test_user_jwt_forwarded_in_authorization(
        self, rag_client_id_token: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """User JWT must be passed in Authorization header."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {"query": "test", "hits": [], "mode": "keyword", "latency_ms": 5}
        mock_httpx_client.request.return_value = mock_response

        with patch.object(rag_client_id_token, "_get_id_token", new=AsyncMock(return_value="id-token")):
            await rag_client_id_token.search("test query", user_jwt="user-jwt-value")

        call_kwargs = mock_httpx_client.request.call_args[1]
        headers = call_kwargs.get("headers", {})
        assert headers.get("Authorization") == "Bearer user-jwt-value"
        assert headers.get("X-Serverless-Authorization") == "Bearer id-token"

    @pytest.mark.asyncio
    async def test_user_jwt_not_set_when_none(
        self, rag_client_local: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """No Authorization header when user_jwt is None."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {"status": "ok"}
        mock_httpx_client.request.return_value = mock_response

        await rag_client_local.status(user_jwt=None)

        call_kwargs = mock_httpx_client.request.call_args[1]
        headers = call_kwargs.get("headers", {})
        assert "Authorization" not in headers


class TestRagClientNewMethods:
    """Tests for run_dry_run, run_ingest, run_golden_eval methods."""

    @pytest.mark.asyncio
    async def test_run_dry_run_sends_correct_path_and_payload(
        self, rag_client_local: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """run_dry_run sends POST to /api/v1/rag/ingest/dry-run."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "source_count": 1, "chunk_count": 5, "embedded_chunk_count": 0,
            "source_paths": ["/tmp/doc.pdf"],
        }
        mock_httpx_client.request.return_value = mock_response

        result = await rag_client_local.run_dry_run(knowledge_root="/custom/root")

        assert result["source_count"] == 1
        call_args, call_kwargs = mock_httpx_client.request.call_args
        assert call_args[1].endswith("/api/v1/rag/ingest/dry-run")
        assert call_kwargs["json"] == {"knowledge_root": "/custom/root"}

    @pytest.mark.asyncio
    async def test_run_dry_run_no_knowledge_root(
        self, rag_client_local: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """run_dry_run with None knowledge_root sends empty payload."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "source_count": 0, "chunk_count": 0, "embedded_chunk_count": 0,
            "source_paths": [],
        }
        mock_httpx_client.request.return_value = mock_response

        await rag_client_local.run_dry_run()

        call_kwargs = mock_httpx_client.request.call_args[1]
        assert call_kwargs["json"] == {}

    @pytest.mark.asyncio
    async def test_run_ingest_sends_correct_payload(
        self, rag_client_local: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """run_ingest sends POST to /api/v1/rag/ingest with correct payload."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "source_count": 2, "chunk_count": 10, "embedded_chunk_count": 5,
            "source_paths": ["/tmp/a.pdf", "/tmp/b.pdf"],
        }
        mock_httpx_client.request.return_value = mock_response

        result = await rag_client_local.run_ingest(
            knowledge_root="/root", embedding_mode="deterministic",
        )

        assert result["source_count"] == 2
        call_args, call_kwargs = mock_httpx_client.request.call_args
        assert call_args[1].endswith("/api/v1/rag/ingest")
        assert call_kwargs["json"] == {
            "knowledge_root": "/root",
            "embedding_mode": "deterministic",
        }

    @pytest.mark.asyncio
    async def test_run_ingest_uses_none_embedding_default(
        self, rag_client_local: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """run_ingest defaults embedding_mode to 'none'."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "source_count": 0, "chunk_count": 0, "embedded_chunk_count": 0,
            "source_paths": [],
        }
        mock_httpx_client.request.return_value = mock_response

        await rag_client_local.run_ingest()

        call_kwargs = mock_httpx_client.request.call_args[1]
        assert call_kwargs["json"]["embedding_mode"] == "none"

    @pytest.mark.asyncio
    async def test_run_golden_eval_sends_correct_payload(
        self, rag_client_local: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """run_golden_eval sends POST to /api/v1/rag/eval/golden."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "case_count": 5, "passed_count": 3, "failed_count": 2,
            "cases": [],
        }
        mock_httpx_client.request.return_value = mock_response

        result = await rag_client_local.run_golden_eval(
            top_k=10, max_cases=3, embedding_mode="google",
        )

        assert result["case_count"] == 5
        call_args, call_kwargs = mock_httpx_client.request.call_args
        assert call_args[1].endswith("/api/v1/rag/eval/golden")
        assert call_kwargs["json"] == {
            "top_k": 10, "max_cases": 3, "embedding_mode": "google",
        }

    @pytest.mark.asyncio
    async def test_run_golden_eval_no_max_cases(
        self, rag_client_local: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """run_golden_eval without max_cases omits it from payload."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "case_count": 0, "passed_count": 0, "failed_count": 0, "cases": [],
        }
        mock_httpx_client.request.return_value = mock_response

        await rag_client_local.run_golden_eval(top_k=5)

        call_kwargs = mock_httpx_client.request.call_args[1]
        assert "max_cases" not in call_kwargs["json"]
        assert call_kwargs["json"]["top_k"] == 5

    @pytest.mark.asyncio
    async def test_new_methods_forward_user_jwt(
        self, rag_client_id_token: RagClient, mock_httpx_client: MagicMock
    ) -> None:
        """All three new methods forward user_jwt via _request."""
        mock_response = MagicMock(spec=httpx.Response)
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "source_count": 0, "chunk_count": 0, "embedded_chunk_count": 0,
            "source_paths": [], "case_count": 0, "passed_count": 0,
            "failed_count": 0, "cases": [],
        }
        mock_httpx_client.request.return_value = mock_response

        with patch.object(rag_client_id_token, "_get_id_token", new=AsyncMock(return_value="tok")):
            await rag_client_id_token.run_dry_run(user_jwt="j1")
            await rag_client_id_token.run_ingest(user_jwt="j2")
            await rag_client_id_token.run_golden_eval(user_jwt="j3")

        calls = mock_httpx_client.request.call_args_list
        assert calls[0][1]["headers"].get("Authorization") == "Bearer j1"
        assert calls[1][1]["headers"].get("Authorization") == "Bearer j2"
        assert calls[2][1]["headers"].get("Authorization") == "Bearer j3"
