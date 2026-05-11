"""Pydantic schemas for RAG ingestion and retrieval endpoints."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field


EmbeddingMode = Literal["none", "deterministic", "google"]


class RagIngestRequest(BaseModel):
    knowledge_root: str | None = None
    embedding_mode: EmbeddingMode = "none"


class RagIngestResponse(BaseModel):
    source_count: int
    chunk_count: int
    embedded_chunk_count: int
    source_paths: list[str]


class RagSearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    intent: str | None = Field(default=None, max_length=80)
    source_type: str | None = Field(default=None, max_length=50)
    discipline: str | None = Field(default=None, max_length=50)
    project_id: uuid.UUID | None = None
    embedding_mode: EmbeddingMode = "none"


class RagCitation(BaseModel):
    chunk_id: uuid.UUID
    chunk_key: str
    source_key: str
    source_path: str
    title: str
    source_type: str
    discipline: str | None
    score: float
    metadata: dict[str, Any]


class RagSearchHit(BaseModel):
    citation: RagCitation
    content: str


class RagSearchResponse(BaseModel):
    query: str
    mode: str
    latency_ms: int
    hits: list[RagSearchHit]
