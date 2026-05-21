"""Current tests for File 04 curated RAG corpus integrity."""

from __future__ import annotations

import pytest

from src.ai.rag.corpus import (
    CHUNK_OVERLAP_CHARS,
    EXCLUDED_PATH_PARTS,
    MAX_CHUNK_CHARS,
    build_knowledge_chunks,
    load_knowledge_documents,
)
from src.ai.rag.golden_eval import load_golden_cases


pytestmark = [pytest.mark.current, pytest.mark.rag]


def test_curated_corpus_loads_documents_and_chunks() -> None:
    documents, chunks = build_knowledge_chunks()

    assert documents, "RAG corpus must contain curated source documents"
    assert chunks, "RAG corpus must produce deterministic chunks"
    assert len(chunks) >= len(documents)


def test_qa_golden_cases_are_not_ingested_as_corpus_sources() -> None:
    documents = load_knowledge_documents()
    source_paths = {document.source_path for document in documents}

    assert all("/qa/" not in path and "\\qa\\" not in path for path in source_paths)
    assert EXCLUDED_PATH_PARTS == {"qa"}


def test_golden_cases_exist_but_are_eval_data_only() -> None:
    cases = load_golden_cases()

    assert cases, "RAG golden eval cases must exist"
    assert all(case.id for case in cases)
    assert any(case.expected_retrieval or case.expected_mapping for case in cases)


def test_chunk_metadata_preserves_source_path_and_type() -> None:
    _documents, chunks = build_knowledge_chunks()

    sample = chunks[0]
    assert sample.chunk_key
    assert sample.metadata["source_path"]
    assert sample.metadata["source_type"]
    assert sample.content_hash


def test_chunk_sizes_respect_configured_limit() -> None:
    _documents, chunks = build_knowledge_chunks()

    max_allowed = MAX_CHUNK_CHARS + CHUNK_OVERLAP_CHARS
    assert all(len(chunk.content) <= max_allowed for chunk in chunks)
