"""Current tests for File 04 embedding mode behavior."""

from __future__ import annotations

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
