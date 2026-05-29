"""Generate a deterministic spec-to-code coverage matrix for SCAFFOLD.

This is agent/tooling evidence only. It does not prove semantic compliance by
itself; it maps canonical source documents to likely product code/test surfaces
so reviewers can see what must be audited next.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "src" / "docs"
OUT_DIR = DOCS / "spec-code"
OUT_JSON = OUT_DIR / "spec_code_coverage_matrix.json"
OUT_MD = OUT_DIR / "SPEC_TO_CODE_COVERAGE_MATRIX.md"

SUPPORTED_DOC_SUFFIXES = {".md", ".txt", ".pdf"}

# Canonical source scope. Excludes agent reports and generated wiki outputs.
SOURCE_INCLUDE_PATTERNS = (
    "src/docs/reference/**/*.md",
    "src/docs/reference/**/*.txt",
    "src/docs/reference/**/*.pdf",
    "src/docs/BIM native Series/**/*.md",
    "src/docs/BIM native Series/**/*.txt",
    "src/docs/BIM native Series/**/*.pdf",
    "src/docs/testing/**/*.md",
    "src/docs/testing/**/*.txt",
    "src/docs/testing/**/*.pdf",
    "src/docs/SCAFFOLD_DOCUMENT_DETAIL_SPECIFICATION*.md",
    "src/docs/SCAFFOLD_GENERATOR_IMPLEMENTATION_GUIDE.md",
    "src/docs/DOCUMENT_GENERATOR_REAL_CODE_HANDOFF.md",
    "src/docs/TECH_DEBT_CLOSURE_LEDGER.md",
)

EXCLUDE_PARTS = {
    ".git",
    ".planning",
    "50_LLM_WIKI",
    "antigravity",
    "coverage",
    "generated",
    "acceptance-runs",
    "__pycache__",
    "node_modules",
}

EXCLUDE_NAME_PATTERNS = (
    re.compile(r"phase[_ -]?\d+", re.IGNORECASE),
    re.compile(r"RCA", re.IGNORECASE),
    re.compile(r"REPORT", re.IGNORECASE),
)


@dataclass(frozen=True)
class Topic:
    topic_id: str
    label: str
    requirement_keywords: tuple[str, ...]
    code_globs: tuple[str, ...]
    test_globs: tuple[str, ...]
    required_doc_patterns: tuple[str, ...] = ()


TOPICS: tuple[Topic, ...] = (
    Topic(
        "brief_nlp_materialization",
        "Brief / NLP / Materialization",
        ("brief", "nlp", "materialization", "project_specs", "mapping", "needs_clarification"),
        (
            "src/backend/app/api/brief.py",
            "src/backend/app/services/brief_materialization.py",
            "src/ai/nlp/**/*.py",
            "src/backend/app/services/runtime_spec.py",
        ),
        (
            "src/backend/tests/services/test_brief_materialization.py",
            "src/backend/tests/llm/**/*.py",
            "src/backend/tests/live/test_live_pipeline.py",
        ),
    ),
    Topic(
        "document_catalog_generation",
        "Document Catalog / Generator Pipeline",
        ("document", "generator", "catalog", "export", "package", "manifest", "zip"),
        (
            "src/backend/app/services/exports.py",
            "src/backend/app/services/package_bundles.py",
            "src/backend/app/services/generators/**/*.py",
            "src/backend/app/api/exports.py",
        ),
        (
            "src/backend/tests/generators/**/*.py",
            "src/backend/tests/semantic/test_generator_content_depth.py",
            "src/backend/tests/semantic/test_zip_manifest.py",
            "src/backend/tests/semantic/test_zip_packages.py",
            "scratch/test_live_file_open_artifacts.py",
        ),
    ),
    Topic(
        "dxf_composition_one_house",
        "DXF Composition / One-House CAD",
        ("dxf", "cad", "one house", "one-house", "floor", "manifest.json", "composition", "AC1024", "$INSUNITS"),
        (
            "src/backend/app/services/generators/dxf_generator.py",
            "src/backend/app/services/generators/drawing_conventions.py",
            "src/backend/app/services/generators/base.py",
            "src/backend/app/services/exports.py",
            "src/backend/app/services/package_bundles.py",
        ),
        (
            "scratch/test_dxf_one_house_contract.py",
            "src/backend/tests/semantic/test_dxf_content.py",
            "src/backend/tests/semantic/test_dxf_full.py",
            "src/backend/tests/semantic/test_mojibake_guard.py",
            "scratch/test_live_file_open_artifacts.py",
        ),
        ("SCAFFOLD_DXF_COMPOSITION_SPEC", "SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT"),
    ),
    Topic(
        "bim_geometry_runtime",
        "BIM Geometry Runtime / Source Data",
        ("geometry", "roomboundaryvertex", "wallsegment", "opening", "roofplane", "footing", "source data"),
        (
            "src/backend/app/models/geometry_runtime.py",
            "src/backend/app/models/bim_core.py",
            "src/backend/app/services/generators/geometry_loader.py",
            "src/database/migrations/versions/*geometry*.py",
        ),
        (
            "src/backend/tests/geometry/**/*.py",
            "src/backend/tests/semantic/test_geometry_document_content.py",
            "src/backend/tests/semantic/test_phase_23_6_contracts.py",
        ),
    ),
    Topic(
        "pdf_xlsx_dxf_file_open",
        "File-Open Proof / PDF XLSX DXF ZIP",
        ("pdf", "xlsx", "dxf", "zip", "file-open", "parser", "pypdf", "openpyxl", "ezdxf"),
        (
            "src/backend/app/services/generators/**/*.py",
            "src/backend/app/services/package_bundles.py",
            "src/backend/tests/helpers/format_validators.py",
        ),
        (
            "scratch/test_live_file_open_artifacts.py",
            "src/backend/tests/semantic/test_xlsx_content.py",
            "src/backend/tests/semantic/test_xlsx_boq.py",
            "src/backend/tests/semantic/test_pdf_*.py",
            "src/backend/tests/semantic/test_dxf_*.py",
            "src/backend/tests/semantic/test_zip_*.py",
        ),
    ),
    Topic(
        "live_post_deploy_acceptance",
        "Live / Post-Deploy Acceptance",
        ("live", "post-deploy", "post deploy", "e2e", "playwright", "evidence", "verdict.json"),
        (
            ".github/workflows/ci-cd.yml",
            "src/frontend/e2e/live-integration.spec.ts",
            "src/backend/app/api/**/*.py",
        ),
        (
            "scratch/test_live_file_open_artifacts.py",
            "src/frontend/e2e/live-integration.spec.ts",
            "src/backend/tests/golden/test_live_acceptance_test_contracts.py",
            "src/backend/tests/live/**/*.py",
        ),
        ("LIVE_ACCEPTANCE_TEST_PROTOCOL", "HUMAN_ACCEPTANCE", "POST_TEST", "TEST_STRATEGY"),
    ),
    Topic(
        "rag_encoding_citations",
        "RAG / Encoding / Citations",
        ("rag", "citation", "embedding", "encoding", "mojibake", "corpus", "source path"),
        (
            "src/ai/rag/**/*.py",
            "src/backend/app/api/rag.py",
            "src/backend/app/services/rag/**/*.py",
            "src/backend/app/models/rag.py",
        ),
        (
            "src/backend/tests/semantic/test_mojibake_guard.py",
            "src/backend/tests/semantic/test_citation_*.py",
            "src/backend/tests/semantic/test_*rag*.py",
            "src/ai/tests/**/*.py",
        ),
    ),
    Topic(
        "security_isolation_governance",
        "Security / Isolation / Governance",
        ("auth", "token", "isolation", "rbac", "pdpa", "permission", "wrong user"),
        (
            "src/backend/app/auth/**/*.py",
            "src/backend/app/security/**/*.py",
            "src/backend/app/middleware/**/*.py",
            "src/backend/app/api/auth.py",
            "src/backend/app/services/auth.py",
        ),
        (
            "src/backend/tests/api/test_auth.py",
            "src/backend/tests/live/test_live_isolation.py",
            "src/backend/tests/live/test_live_roles.py",
            "src/backend/tests/golden/test_live_acceptance_test_contracts.py",
            "src/backend/tests/middleware/**/*.py",
        ),
    ),
    Topic(
        "frontend_canvas_visual_qa",
        "Frontend / Canvas / Visual QA",
        ("frontend", "canvas", "visual", "responsive", "screenshot", "layout", "overflow", "konva"),
        (
            "src/frontend/src/**/*.ts",
            "src/frontend/src/**/*.tsx",
            "src/frontend/e2e/**/*.ts",
        ),
        (
            "src/frontend/e2e/**/*.ts",
            "src/frontend/src/**/*.test.tsx",
            "src/backend/tests/live/test_live_pipeline.py",
        ),
        ("VISUAL_QA", "FRONTEND", "HUMAN_ACCEPTANCE"),
    ),
    Topic(
        "review_packet_evidence",
        "Review Packet / Evidence Verdict",
        ("review packet", "verdict", "coverage-matrix", "artifact-index", "lineage", "evidence"),
        (
            "src/backend/app/services/review_packet/**/*.py",
            "scratch/governance/**/*.ps1",
            ".github/workflows/ci-cd.yml",
        ),
        (
            "src/backend/tests/**/*review_packet*.py",
            "src/backend/tests/golden/test_live_acceptance_test_contracts.py",
            "scratch/test_live_file_open_artifacts.py",
        ),
    ),
)


def is_excluded(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    parts = set(rel.parts)
    if parts.intersection(EXCLUDE_PARTS):
        return True
    name = path.name
    return any(pattern.search(name) for pattern in EXCLUDE_NAME_PATTERNS)


def discover_source_docs() -> list[Path]:
    seen: set[Path] = set()
    docs: list[Path] = []
    for pattern in SOURCE_INCLUDE_PATTERNS:
        for path in ROOT.glob(pattern):
            if not path.is_file() or path.suffix.lower() not in SUPPORTED_DOC_SUFFIXES:
                continue
            resolved = path.resolve()
            if resolved in seen or is_excluded(resolved):
                continue
            seen.add(resolved)
            docs.append(resolved)
    return sorted(docs, key=lambda item: item.relative_to(ROOT).as_posix().lower())


def read_text(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        return f"{path.stem}\n{path.relative_to(ROOT).as_posix()}\nPDF metadata only."
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="replace")


def extract_headings(text: str) -> list[str]:
    headings: list[str] = []
    for line in text.splitlines():
        match = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*$", line)
        if match:
            headings.append(match.group(1).strip())
    return headings


def count_keyword_hits(text: str, keywords: Iterable[str]) -> int:
    lower = text.lower()
    hits = 0
    for keyword in keywords:
        key = keyword.lower()
        if not key:
            continue
        hits += lower.count(key)
    return hits


def count_distinct_keywords(text: str, keywords: Iterable[str]) -> int:
    lower = text.lower()
    return sum(1 for keyword in keywords if keyword.lower() in lower)


def glob_existing(patterns: Iterable[str]) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for pattern in patterns:
        for path in ROOT.glob(pattern):
            if not path.is_file() or is_excluded(path.resolve()):
                continue
            rel = path.relative_to(ROOT).as_posix()
            if rel not in seen:
                seen.add(rel)
                found.append(rel)
    return sorted(found)


def build_matrix() -> dict[str, object]:
    source_docs = discover_source_docs()
    doc_records: list[dict[str, object]] = []
    doc_texts: dict[str, str] = {}

    for path in source_docs:
        rel = path.relative_to(ROOT).as_posix()
        text = read_text(path)
        doc_texts[rel] = text
        doc_records.append(
            {
                "path": rel,
                "bytes": path.stat().st_size,
                "extension": path.suffix.lower(),
                "headings": extract_headings(text)[:24],
            }
        )

    topic_rows: list[dict[str, object]] = []
    for topic in TOPICS:
        matched_docs: list[dict[str, object]] = []
        for rel, text in doc_texts.items():
            score = count_keyword_hits(text, topic.requirement_keywords)
            distinct = count_distinct_keywords(text, topic.requirement_keywords)
            required_bonus = sum(1 for pattern in topic.required_doc_patterns if pattern.lower() in rel.lower())
            if required_bonus or distinct >= 2 or score >= 5:
                matched_docs.append(
                    {
                        "path": rel,
                        "score": score + required_bonus * 25,
                        "keyword_hits": score,
                        "distinct_keywords": distinct,
                    }
                )
        matched_docs.sort(key=lambda item: (-int(item["score"]), str(item["path"])))

        code_surfaces = glob_existing(topic.code_globs)
        test_surfaces = glob_existing(topic.test_globs)

        if not matched_docs:
            verdict = "NO_CANONICAL_SPEC"
        elif not code_surfaces:
            verdict = "SPEC_WITHOUT_CODE_SURFACE"
        elif not test_surfaces:
            verdict = "CODE_SURFACE_WITHOUT_TEST_SURFACE"
        else:
            verdict = "SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW"

        topic_rows.append(
            {
                "topic_id": topic.topic_id,
                "label": topic.label,
                "verdict": verdict,
                "source_docs": matched_docs[:12],
                "source_doc_count": len(matched_docs),
                "code_surfaces": code_surfaces,
                "test_surfaces": test_surfaces,
                "requirement_keywords": list(topic.requirement_keywords),
            }
        )

    return {
        "schema": "scaffold.spec_code_coverage_matrix.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(ROOT),
        "source_scope": {
            "include_patterns": list(SOURCE_INCLUDE_PATTERNS),
            "exclude_parts": sorted(EXCLUDE_PARTS),
            "exclude_name_patterns": [pattern.pattern for pattern in EXCLUDE_NAME_PATTERNS],
            "note": (
                "Canonical docs only. Excludes 50_LLM_WIKI, antigravity, .planning, "
                "phase/RCA/report handoffs, generated outputs, and acceptance run evidence."
            ),
        },
        "source_docs": doc_records,
        "topic_rows": topic_rows,
    }


def md_escape(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(matrix: dict[str, object]) -> str:
    rows = matrix["topic_rows"]  # type: ignore[index]
    docs = matrix["source_docs"]  # type: ignore[index]
    lines: list[str] = [
        "# SCAFFOLD - Spec-to-Code Coverage Matrix",
        "",
        "> Generated evidence map. This file routes canonical specs to likely code/test surfaces.",
        "> It is not a semantic proof that implementation is correct.",
        "",
        f"- Generated at: `{matrix['generated_at']}`",
        f"- Source docs: `{len(docs)}`",
        "- Excluded: `src/docs/50_LLM_WIKI/`, `src/docs/antigravity/`, `.planning/`, phase/RCA/report handoffs, generated outputs, acceptance-run evidence",
        "",
        "## Verdict Meaning",
        "",
        "| Verdict | Meaning |",
        "|---|---|",
        "| `SURFACE_MAPPED_NEEDS_SEMANTIC_REVIEW` | Spec keywords, code surfaces, and test surfaces exist. A reviewer must still verify behavior. |",
        "| `CODE_SURFACE_WITHOUT_TEST_SURFACE` | Code surface exists but no obvious tests were found by the matrix. |",
        "| `SPEC_WITHOUT_CODE_SURFACE` | Canonical spec exists but no obvious implementation surface was found. |",
        "| `NO_CANONICAL_SPEC` | No matching canonical source doc was found in the selected scope. |",
        "",
        "## Topic Matrix",
        "",
        "| Topic | Verdict | Source Docs | Code Surfaces | Test Surfaces |",
        "|---|---:|---:|---:|---:|",
    ]

    for row in rows:  # type: ignore[assignment]
        lines.append(
            "| {label} | `{verdict}` | {source_doc_count} | {code_count} | {test_count} |".format(
                label=md_escape(row["label"]),
                verdict=md_escape(row["verdict"]),
                source_doc_count=row["source_doc_count"],
                code_count=len(row["code_surfaces"]),
                test_count=len(row["test_surfaces"]),
            )
        )

    lines.extend(["", "## Topic Details", ""])
    for row in rows:  # type: ignore[assignment]
        lines.extend(
            [
                f"### {row['label']}",
                "",
                f"- Verdict: `{row['verdict']}`",
                f"- Requirement keywords: `{', '.join(row['requirement_keywords'])}`",
                "",
                "Top source docs:",
            ]
        )
        for doc in row["source_docs"][:8]:
            lines.append(f"- `{doc['path']}` (score `{doc['score']}`)")
        if not row["source_docs"]:
            lines.append("- None found")

        lines.append("")
        lines.append("Code surfaces:")
        for path in row["code_surfaces"][:16]:
            lines.append(f"- `{path}`")
        if not row["code_surfaces"]:
            lines.append("- None found")

        lines.append("")
        lines.append("Test surfaces:")
        for path in row["test_surfaces"][:16]:
            lines.append(f"- `{path}`")
        if not row["test_surfaces"]:
            lines.append("- None found")
        lines.append("")

    lines.extend(["## Source Documents", ""])
    for doc in docs:  # type: ignore[assignment]
        lines.append(f"- `{doc['path']}` ({doc['extension']}, {doc['bytes']} bytes)")

    lines.append("")
    return "\n".join(lines)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    matrix = build_matrix()
    OUT_JSON.write_text(json.dumps(matrix, indent=2, ensure_ascii=False), encoding="utf-8")
    OUT_MD.write_text(render_markdown(matrix), encoding="utf-8")
    print(f"Wrote {OUT_JSON.relative_to(ROOT)}")
    print(f"Wrote {OUT_MD.relative_to(ROOT)}")
    print(f"Source docs: {len(matrix['source_docs'])}")
    print(f"Topic rows: {len(matrix['topic_rows'])}")


if __name__ == "__main__":
    main()
