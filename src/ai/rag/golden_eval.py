"""Golden test case loader for lightweight RAG evaluation."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from src.ai.rag.corpus import DEFAULT_KNOWLEDGE_ROOT


DEFAULT_GOLDEN_CASES_PATH = DEFAULT_KNOWLEDGE_ROOT / "qa" / "golden_test_cases.yaml"


@dataclass(frozen=True)
class GoldenCase:
    """One retrieval or mapping scenario from the curated QA file."""

    id: str
    intent: str
    input: str
    expected_retrieval: list[str] = field(default_factory=list)
    expected_mapping: dict[str, str] = field(default_factory=dict)
    must_ask: list[str] = field(default_factory=list)
    forbidden: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


def load_golden_cases(path: str | Path | None = None) -> list[GoldenCase]:
    """Load RAG QA cases without treating them as retrieval source documents."""

    case_path = Path(path) if path is not None else DEFAULT_GOLDEN_CASES_PATH
    payload = yaml.safe_load(case_path.read_text(encoding="utf-8")) or {}
    cases: list[GoldenCase] = []
    for raw in payload.get("tests", []):
        if not isinstance(raw, dict):
            continue
        cases.append(
            GoldenCase(
                id=str(raw["id"]),
                intent=str(raw.get("intent") or "unknown"),
                input=str(raw.get("input") or ""),
                expected_retrieval=[str(item) for item in raw.get("expected_retrieval", [])],
                expected_mapping={
                    str(key): str(value)
                    for key, value in (raw.get("expected_mapping") or {}).items()
                },
                must_ask=[str(item) for item in raw.get("must_ask", [])],
                forbidden=[str(item) for item in raw.get("forbidden", [])],
                metadata={key: value for key, value in raw.items() if key not in {"id", "intent", "input"}},
            )
        )
    return cases
