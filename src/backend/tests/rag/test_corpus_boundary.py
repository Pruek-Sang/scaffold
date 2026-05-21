"""Current tests for File 04 Level C RAG corpus user-data boundary."""

from __future__ import annotations

import pytest

from src.ai.rag.corpus import load_knowledge_documents


pytestmark = [pytest.mark.current, pytest.mark.rag]


FORBIDDEN_USER_DATA_PATH_PARTS = (
    "/projects/",
    "/brief/",
    "/conversations/",
    "/exports/",
    "/acceptance-runs/",
    "/scratch/",
)


def test_rag_source_paths_do_not_point_to_user_data_locations() -> None:
    documents = load_knowledge_documents()
    paths = [document.source_path.replace("\\", "/").lower() for document in documents]

    leaks = [
        path
        for path in paths
        if any(forbidden in path for forbidden in FORBIDDEN_USER_DATA_PATH_PARTS)
    ]
    assert leaks == []


def test_rag_source_paths_stay_under_curated_knowledge_root() -> None:
    documents = load_knowledge_documents()

    assert all(document.source_path.startswith("src/RAG Knowledge/") for document in documents)


def test_rag_sources_are_active_curated_document_types() -> None:
    documents = load_knowledge_documents()
    allowed = {
        "assumption_policy",
        "catalog",
        "formula_reference",
        "glossary",
        "jurisdiction_profile",
        "knowledge",
        "quality_gate",
        "validation_policy",
    }

    assert {document.source_type for document in documents}.issubset(allowed)
