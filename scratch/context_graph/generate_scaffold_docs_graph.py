"""Generate a deterministic SCAFFOLD docs knowledge graph.

This script intentionally avoids LLM calls. It parses Markdown/text headings,
indexes PDF files as metadata nodes, explicit filename references, and
lightweight keyword topics so agents can navigate docs before implementation.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "src" / "docs"
OUT = DOCS / "50_LLM_WIKI" / "generated"


SUPPORTED_DOC_SUFFIXES = {".md", ".txt", ".pdf"}

KNOWN_GROUPS: dict[str, tuple[str, str]] = {
    "50_LLM_WIKI": ("llm_wiki", "LLM Wiki"),
    "BIM native Series": ("bim_native", "BIM Native Series"),
    "governance": ("governance", "Governance Docs"),
    "reference": ("reference", "Reference Docs"),
    "testing": ("testing", "Testing Docs"),
}

TOPIC_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("brief", "Brief / NLP / RAG", ("brief", "nlp", "rag", "citation", "mapping")),
    ("bim_model", "BIM Model / Source Of Truth", ("bim", "model", "source of truth", "property<")),
    ("geometry", "Geometry / CAD / DXF", ("geometry", "cad", "dxf", "wall", "door", "window", "roof", "foundation", "section")),
    ("documents", "Document Generation", ("document", "pdf", "xlsx", "boq", "schedule", "zip", "export")),
    ("validation", "Validation / Rules / Evidence", ("validation", "rule", "evidence", "review packet", "acceptance")),
    ("live_test", "Live / Post-Deploy Acceptance", ("live", "post-deploy", "post deploy", "e2e", "playwright")),
    ("frontend", "Frontend / Canvas / UX", ("frontend", "canvas", "component", "konva", "ui", "propertyfield")),
    ("storage", "Storage / Artifact / Package", ("storage", "s3", "r2", "artifact", "manifest", "download")),
    ("realtime", "Realtime / Sync / Collaboration", ("websocket", "realtime", "sync", "presence", "conflict")),
    ("failure", "Failure Modes / Recovery", ("failure", "error", "recovery", "runbook", "chaos")),
    ("observability", "Observability / Cost / Monitoring", ("observability", "metrics", "monitoring", "cost", "quota")),
    ("security", "Security / Isolation / Governance", ("auth", "rbac", "pdpa", "isolation", "permission", "token")),
)

ROUTE_SEEDS: dict[str, list[str]] = {
    "Brief / NLP / RAG": [
        "src/docs/BIM native Series/SCAFFOLD_AI_SERVICE_SPEC.md",
        "src/docs/BIM native Series/SCAFFOLD_BIM_NATIVE_AI_COMMAND_GUIDE.md",
        "src/docs/BIM native Series/AI_DOCUMENT_TEST_HANDOFF/2026-05-20_LIVE_BRIEF_NLP_MATERIALIZATION_RCA_HANDOFF.md",
    ],
    "Document Generation": [
        "src/docs/BIM native Series/SCAFFOLD_DOCUMENT_GENERATOR_SPEC.md",
        "src/docs/BIM native Series/SCAFFOLD_DOCUMENT_CATALOG.md",
        "src/docs/BIM native Series/SCAFFOLD_02_document_engine_spec.txt",
        "src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC.md",
        "src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md",
        "src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md",
        "src/docs/reference/SCAFFOLD_DOCUMENT_CATALOG_ADDENDUM_v2.md",
        "src/docs/reference/SCAFFOLD_DOCUMENT_LAYOUT_SPECIFICATION.md",
    ],
    "Geometry / CAD / DXF": [
        "src/docs/BIM native Series/SCAFFOLD_03_text_to_2d_cad_plugin_spec.txt",
        "src/docs/BIM native Series/SCAFFOLD_BIM_NATIVE_ENGINEER_HANDOFF.md",
        "src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC.md",
        "src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md",
        "src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md",
        "src/docs/reference/SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md",
        "src/docs/reference/SCAFFOLD_BIM_CONVENTION_ADDENDUM_v1.1.md",
    ],
    "Validation / Rules / Evidence": [
        "src/docs/BIM native Series/SCAFFOLD_VALIDATION_ENGINE_SPEC.md",
        "src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md",
        "src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md",
        "src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md",
        "src/docs/testing/SCAFFOLD_TEST_CANONICAL_AND_COVERAGE.md",
        "src/docs/testing/SCAFFOLD_TEST_IMPLEMENTATION_PLAN.md",
        "src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md",
        "src/docs/governance/REVIEW_PACKET_CONTRACT.md",
    ],
    "Live / Post-Deploy Acceptance": [
        "src/docs/testing/LIVE_ACCEPTANCE_TEST_PROTOCOL.md",
        "src/docs/testing/SCAFFOLD_HUMAN_ACCEPTANCE_TEST_DESIGN.md",
        "src/docs/testing/SCAFFOLD_TEST_STRATEGY_AND_LIVE_TESTING.md",
        "src/docs/testing/SCAFFOLD_TEST_CANONICAL_AND_COVERAGE.md",
        "src/docs/testing/SCAFFOLD_TEST_IMPLEMENTATION_PLAN.md",
        "src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md",
        "src/docs/BIM native Series/AI_DOCUMENT_TEST_HANDOFF/2026-05-20_PIPELINE_CODE_VS_BIM_NATIVE_HANDOFF.md",
    ],
    "Frontend / Canvas / UX": [
        "src/docs/BIM native Series/SCAFFOLD_FRONTEND_HANDOFF.md",
        "src/docs/BIM native Series/SCAFFOLD_COMPONENT_LIBRARY.md",
        "src/docs/BIM native Series/SCAFFOLD_DESIGN.md",
    ],
    "Track B — Test / Acceptance / DoD Contract": [
        "src/docs/reference/SCAFFOLD_DEFINITION_OF_DONE.md",
        "src/docs/reference/SCAFFOLD_DEFINITION_OF_DONE_v1.1.md",
        "src/docs/reference/SCAFFOLD_TEST_HANDOFF_ADDENDUM_v1.1.md",
        "src/docs/reference/Refactor/00_MASTER_TEST_PLAN.md",
        "src/docs/reference/Refactor/01_LINEAGE_AND_SCENARIO_MATRIX.md",
        "src/docs/reference/Refactor/02_DOCUMENT_SEMANTIC_TESTS.md",
        "src/docs/reference/Refactor/03_LIVE_ACCEPTANCE_AND_ISOLATION.md",
        "src/docs/reference/Refactor/04_RAG_AND_ENCODING_TESTS.md",
        "src/docs/reference/Refactor/05_DATA_POLLUTION_AND_GOVERNANCE.md",
        "src/docs/reference/Refactor/06_REVIEW_PACKET_TEMPLATE.md",
        "src/docs/testing/SCAFFOLD_HUMAN_ACCEPTANCE_TEST_DESIGN.md",
        "src/docs/testing/post-test/PHASE_23_5_HUMAN_ACCEPTANCE_POST_TEST_CASES.md",
        "src/docs/testing/SCAFFOLD_VISUAL_QA_TEST_DESIGN.md",
        "src/docs/testing/SCAFFOLD_TEST_STRATEGY_AND_LIVE_TESTING.md",
        "src/docs/testing/SCAFFOLD_TEST_CANONICAL_AND_COVERAGE.md",
        "src/docs/testing/SCAFFOLD_TEST_IMPLEMENTATION_PLAN.md",
        "src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md",
        "src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md",
    ],
    "DXF Composition / BIM Geometry Runtime": [
        "src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC.md",
        "src/docs/BIM native Series/SCAFFOLD_DXF_COMPOSITION_SPEC_v2.md",
        "src/docs/testing/SCAFFOLD_DXF_TEST_AND_VERDICT_CONTRACT_v2.md",
        "src/docs/testing/SCAFFOLD_CAD_QUALITY_GATE.md",
        "src/docs/antigravity/SCAFFOLD_DXF_COMPOSITION_REALITY_MAP.md",
        "src/docs/antigravity/dxf_composition_handoff.md",
        "src/docs/reference/SCAFFOLD_BIM_GEOMETRY_AND_DRAWING_CONVENTION.md",
        "src/docs/reference/SCAFFOLD_BIM_CONVENTION_ADDENDUM_v1.1.md",
        "src/docs/antigravity/DOCUMENT_GEOMETRY_RUNTIME_MODEL_HANDOFF.md",
    ],
}


@dataclass(frozen=True)
class DocFile:
    path: Path
    rel: str
    group_id: str
    group_label: str
    title: str
    headings: list[str]
    text: str


def group_for_path(path: Path) -> tuple[str, str]:
    rel_parts = path.relative_to(DOCS).parts
    if len(rel_parts) == 1:
        return "docs_root", "Docs Root"
    first = rel_parts[0]
    known = KNOWN_GROUPS.get(first)
    if known:
        return known
    return node_id("group", first).removeprefix("group_"), first.replace("_", " ").replace("-", " ").title()


def iter_docs() -> Iterable[DocFile]:
    for path in sorted(DOCS.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_DOC_SUFFIXES:
            continue
        if "generated" in path.relative_to(DOCS).parts:
            continue
        group_id, group_label = group_for_path(path)
        rel = path.relative_to(ROOT).as_posix()
        if path.suffix.lower() == ".pdf":
            text = f"{path.stem} {rel}"
            headings: list[str] = []
            title = path.stem
        else:
            text = path.read_text(encoding="utf-8", errors="replace")
            headings = extract_headings(text)
            title = headings[0] if headings else path.stem
        yield DocFile(path, rel, group_id, group_label, title, headings[:30], text)


def extract_headings(text: str) -> list[str]:
    headings: list[str] = []
    for line in text.splitlines():
        match = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*$", line)
        if match:
            headings.append(match.group(1).strip())
    return headings


def node_id(prefix: str, value: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_").lower()
    return f"{prefix}_{clean}"[:180]


def mermaid_label(text: str, max_len: int = 64) -> str:
    clean = re.sub(r"\s+", " ", text.replace('"', "'")).strip()
    if len(clean) > max_len:
        clean = clean[: max_len - 3] + "..."
    return clean


def build_graph() -> dict[str, object]:
    docs = list(iter_docs())
    nodes: dict[str, dict[str, object]] = {
        "scaffold_docs": {"id": "scaffold_docs", "kind": "root", "label": "SCAFFOLD Docs Graph"},
    }
    edges: list[dict[str, str]] = []

    groups = sorted({(doc.group_id, doc.group_label) for doc in docs}, key=lambda item: item[1])
    for group_id, group_label in groups:
        gid = node_id("group", group_id)
        nodes[gid] = {"id": gid, "kind": "group", "label": group_label}
        edges.append({"source": "scaffold_docs", "target": gid, "relation": "contains"})

    doc_ids_by_rel: dict[str, str] = {}
    basenames: dict[str, str] = {}
    for doc in docs:
        did = node_id("doc", doc.rel)
        doc_ids_by_rel[doc.rel] = did
        basenames[doc.path.name.lower()] = did
        nodes[did] = {
            "id": did,
            "kind": "document",
            "label": doc.title,
            "path": doc.rel,
            "group": doc.group_id,
            "headings": doc.headings,
            "bytes": doc.path.stat().st_size,
            "extension": doc.path.suffix.lower(),
        }
        edges.append({"source": node_id("group", doc.group_id), "target": did, "relation": "contains"})

    for topic_id, topic_label, keywords in TOPIC_RULES:
        tid = node_id("topic", topic_id)
        nodes[tid] = {"id": tid, "kind": "topic", "label": topic_label, "keywords": list(keywords)}
        edges.append({"source": "scaffold_docs", "target": tid, "relation": "routes_to"})

    for doc in docs:
        did = doc_ids_by_rel[doc.rel]
        low = doc.text.lower()
        for topic_id, topic_label, keywords in TOPIC_RULES:
            if any(keyword in low for keyword in keywords):
                edges.append({"source": did, "target": node_id("topic", topic_id), "relation": "mentions"})
        for basename, target_id in basenames.items():
            if basename != doc.path.name.lower() and basename in low:
                edges.append({"source": did, "target": target_id, "relation": "references"})

    for route_label, paths in ROUTE_SEEDS.items():
        route_id = node_id("route", route_label)
        nodes[route_id] = {"id": route_id, "kind": "route", "label": route_label}
        edges.append({"source": "scaffold_docs", "target": route_id, "relation": "agent_route"})
        for rel in paths:
            did = doc_ids_by_rel.get(rel)
            if did:
                edges.append({"source": route_id, "target": did, "relation": "must_read"})

    # De-duplicate edges while keeping order.
    seen: set[tuple[str, str, str]] = set()
    unique_edges: list[dict[str, str]] = []
    for edge in edges:
        key = (edge["source"], edge["target"], edge["relation"])
        if key not in seen:
            seen.add(key)
            unique_edges.append(edge)

    return {
        "schema": "scaffold.docs_graph.v1",
        "root": str(ROOT),
        "generated_by": "scratch/context_graph/generate_scaffold_docs_graph.py",
        "node_count": len(nodes),
        "edge_count": len(unique_edges),
        "nodes": list(nodes.values()),
        "edges": unique_edges,
    }


def write_json(graph: dict[str, object]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "scaffold_docs_graph.json").write_text(
        json.dumps(graph, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def write_mermaid(graph: dict[str, object]) -> None:
    nodes = {node["id"]: node for node in graph["nodes"]}  # type: ignore[index]
    lines = [
        "%% SCAFFOLD docs graph. Generated deterministically; do not edit by hand.",
        "graph TD",
    ]
    for node in graph["nodes"]:  # type: ignore[index]
        node_id_value = str(node["id"])
        label = mermaid_label(str(node.get("label", node_id_value)))
        shape = "[{}]"
        if node.get("kind") == "topic":
            shape = "([{}])"
        elif node.get("kind") == "route":
            shape = "{{{}}}"
        lines.append(f'  {node_id_value}{shape.format(label)}')
    for edge in graph["edges"]:  # type: ignore[index]
        src = edge["source"]
        dst = edge["target"]
        rel = edge["relation"]
        if src in nodes and dst in nodes:
            lines.append(f"  {src} -- {rel} --> {dst}")
    (OUT / "scaffold_docs_graph.mmd").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_index(graph: dict[str, object]) -> None:
    docs = [node for node in graph["nodes"] if node.get("kind") == "document"]  # type: ignore[index]
    topics = [node for node in graph["nodes"] if node.get("kind") == "topic"]  # type: ignore[index]
    routes = [node for node in graph["nodes"] if node.get("kind") == "route"]  # type: ignore[index]

    lines = [
        "# SCAFFOLD Docs Graph Index",
        "",
        "Generated deterministic graph for Cipher, Antigravity, and reviewers.",
        "",
        f"- Nodes: `{graph['node_count']}`",
        f"- Edges: `{graph['edge_count']}`",
        "- JSON: `scaffold_docs_graph.json`",
        "- Mermaid: `scaffold_docs_graph.mmd`",
        "",
        "## Agent Routes",
        "",
    ]
    for route in sorted(routes, key=lambda item: str(item["label"])):
        lines.append(f"- **{route['label']}** (`{route['id']}`)")
    lines += ["", "## Topics", ""]
    for topic in sorted(topics, key=lambda item: str(item["label"])):
        lines.append(f"- **{topic['label']}**: `{', '.join(topic.get('keywords', []))}`")
    lines += ["", "## Documents", ""]
    for doc in sorted(docs, key=lambda item: str(item.get("path", ""))):
        path = str(doc["path"])
        title = str(doc["label"])
        docs_relative = path.removeprefix("src/docs/")
        target = f"../../{docs_relative}"
        if " " in target:
            target = f"<{target}>"
        lines.append(f"- [{path}]({target}): {title}")
    (OUT / "scaffold_docs_graph_index.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    graph = build_graph()
    write_json(graph)
    write_mermaid(graph)
    write_index(graph)
    print(f"wrote {OUT / 'scaffold_docs_graph.json'}")
    print(f"wrote {OUT / 'scaffold_docs_graph.mmd'}")
    print(f"wrote {OUT / 'scaffold_docs_graph_index.md'}")
    print(f"nodes={graph['node_count']} edges={graph['edge_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
