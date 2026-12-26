"""Current tests for File 04 embedding mode behavior."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID

import pytest

from app.services.rag.service import _provider_for_mode
from src.ai.rag.embeddings import DeterministicEmbeddingProvider, GoogleEmbeddingProvider


pytestmark = [pytest.mark.current, pytest.mark.rag]


def test_none_embedding_mode_uses_keyword_retrieval() -> None:
    assert _provider_for_mode("none") is None


def test_deterministic_embedding_mode_is_offline_and_stable() -> None:
    provider = _provider_for_mode("deterministic")

    assert isinstance(provider, DeterministicEmbeddingProvider)
    assert provider.model == "deterministic-local"
    assert provider.dimensions > 0


def test_google_embedding_mode_requires_secret_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("GOOGLE_API_KEY", "test-only-not-a-real-secret")

    provider = _provider_for_mode("google")

    assert isinstance(provider, GoogleEmbeddingProvider)
    assert provider.model
    assert provider.dimensions > 0


def test_invalid_embedding_mode_fails_closed() -> None:
    with pytest.raises(ValueError, match="Unsupported embedding mode"):
        _provider_for_mode("open")  # type: ignore[arg-type]


@pytest.mark.asyncio
@pytest.mark.parametrize("external", [False, True])
async def test_brief_requests_keyword_search_on_both_paths(monkeypatch, external: bool) -> None:
    from app.api import brief

    uid, project = UUID(int=1), UUID(int=2)
    search = AsyncMock(return_value={"hits": []} if external else SimpleNamespace(hits=[]))
    client = SimpleNamespace(search=search)
    monkeypatch.setattr(brief, "_get_rag_client_for_brief", lambda: client if external else None)
    monkeypatch.setattr(brief, "RagService", lambda db: client if not external else None)
    result = await brief._search_rag_for_brief("two floors", project, SimpleNamespace(id=uid), object())
    assert result.hits == []
    search.assert_awaited_once()
    params = search.await_args.kwargs
    assert params["embedding_mode"] == "none"
    assert params["intent"] == "brief_mapping"
    if external:
        assert "user_jwt" in params
    else:
        assert (params["project_id"], params["user_id"]) == (project, uid)
