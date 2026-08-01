"""Embedding providers for RAG ingestion and retrieval."""

from __future__ import annotations

import hashlib
import math
import os
from abc import ABC, abstractmethod
from collections.abc import Iterable
from typing import Any, Literal

EmbeddingTask = Literal["document", "query"]


class EmbeddingProvider(ABC):
    """Provider contract used by backend RAG services."""

    model: str
    dimensions: int

    @abstractmethod
    async def embed(self, texts: list[str], *, task: EmbeddingTask) -> list[list[float]]:
        """Return one vector per input text."""


class DeterministicEmbeddingProvider(EmbeddingProvider):
    """Stable local embedding for tests and offline smoke validation."""

    def __init__(self, model: str = "deterministic-local", dimensions: int = 768) -> None:
        self.model = model
        self.dimensions = dimensions

    async def embed(self, texts: list[str], *, task: EmbeddingTask) -> list[list[float]]:
        return [self._embed_one(f"{task}:{text}") for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        values: list[float] = []
        seed = text.encode("utf-8")
        counter = 0
        while len(values) < self.dimensions:
            digest = hashlib.sha256(seed + counter.to_bytes(4, "big")).digest()
            values.extend((byte / 127.5) - 1.0 for byte in digest)
            counter += 1
        vector = values[: self.dimensions]
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]


class GoogleEmbeddingProvider(EmbeddingProvider):
    """Google Gemini embedding provider.

    The API key is read from GOOGLE_API_KEY by default. Secrets stay in the
    environment or secret manager and are never stored in repository files.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = "gemini-embedding-2",
        dimensions: int = 768,
    ) -> None:
        self.api_key = api_key or os.getenv("GOOGLE_API_KEY")
        if not self.api_key:
            raise RuntimeError("GOOGLE_API_KEY is required for Google embeddings")
        self.model = model
        self.dimensions = dimensions

    async def embed(self, texts: list[str], *, task: EmbeddingTask) -> list[list[float]]:
        try:
            from google import genai  # type: ignore[import-not-found]
            from google.genai import types  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError("Install google-genai to use Google embeddings") from exc

        task_type = "RETRIEVAL_DOCUMENT" if task == "document" else "RETRIEVAL_QUERY"
        client = genai.Client(api_key=self.api_key)
        config = types.EmbedContentConfig(
            output_dimensionality=self.dimensions,
            task_type=task_type,
        )
        response = client.models.embed_content(
            model=self.model,
            contents=texts,
            config=config,
        )
        raw_embeddings = getattr(response, "embeddings", None)
        if raw_embeddings is None:
            single = getattr(response, "embedding", None)
            raw_embeddings = [single] if single is not None else []
        vectors = [_values_from_embedding(item) for item in raw_embeddings]
        if len(vectors) != len(texts):
            raise RuntimeError("Google embedding response count did not match request count")
        return vectors


def vector_literal(vector: Iterable[float]) -> str:
    """Serialize a Python vector into pgvector text literal form."""

    return "[" + ",".join(f"{value:.8f}" for value in vector) + "]"


def _values_from_embedding(item: object) -> list[float]:
    values: Any = getattr(item, "values", item)
    return [float(value) for value in values]  # type: ignore[arg-type]
