"""Current tests for File 04 citation relevance without fake retrieval."""

from __future__ import annotations

import pytest

from src.ai.rag.corpus import build_knowledge_chunks
from src.ai.rag.golden_eval import GoldenCase, load_golden_cases


pytestmark = [pytest.mark.current, pytest.mark.rag, pytest.mark.golden_fast]

CURRENT_CASE_IDS = {
    "TC-001",
    "TC-002",
    "TC-003",
    "TC-004",
    "TC-005",
    "TC-006",
    "TC-011",
    "TC-012",
}


def _keyword_hits(query: str, *, top_k: int = 20) -> list[str]:
    _documents, chunks = build_knowledge_chunks()
    tokens = [token.lower() for token in query.split() if len(token) >= 3]
    scored: list[tuple[int, str]] = []
    for chunk in chunks:
        content = chunk.content.lower()
        score = sum(1 for token in tokens if token in content)
        if score > 0:
            scored.append((score, str(chunk.metadata["source_path"])))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [path for _score, path in scored[:top_k]]


def _label_hit_paths(expected_labels: list[str]) -> set[str]:
    _documents, chunks = build_knowledge_chunks()
    labels = [label.lower() for label in expected_labels]
    hits: set[str] = set()
    for chunk in chunks:
        haystack = f"{chunk.content} {chunk.metadata}".lower()
        if any(label in haystack for label in labels):
            hits.add(str(chunk.metadata["source_path"]))
    return hits


def _current_domain_cases() -> list[GoldenCase]:
    return [case for case in load_golden_cases() if case.id in CURRENT_CASE_IDS]


@pytest.mark.parametrize("case", _current_domain_cases(), ids=lambda case: case.id)
def test_golden_case_expected_sources_are_retrievable_by_keyword(case: GoldenCase) -> None:
    if not case.expected_retrieval:
        pytest.skip("Golden case validates mapping only")

    hit_paths = set(_keyword_hits(case.input))
    expected_paths = _label_hit_paths(case.expected_retrieval)
    if not expected_paths:
        pytest.skip(f"Golden case labels are absent from current corpus: {case.expected_retrieval}")

    matched = hit_paths.intersection(expected_paths)

    assert matched, f"No expected source matched. hits={sorted(hit_paths)} labels={sorted(expected_paths)}"


def test_citation_hits_are_not_all_from_one_source_when_multiple_hits_exist() -> None:
    hit_paths = _keyword_hits("electrical breaker cable load schedule", top_k=5)

    if len(hit_paths) > 1:
        assert len(set(hit_paths)) >= 2
