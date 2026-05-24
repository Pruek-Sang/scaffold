"""Export the deterministic SCAFFOLD docs graph to graphify-out format.

This is intentionally a no-LLM adapter. It gives Graphify-compatible query,
path, explain, and MCP tools an immediately usable graph based on the curated
SCAFFOLD docs graph.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src" / "docs" / "50_LLM_WIKI" / "generated" / "scaffold_docs_graph.json"
OUT = ROOT / "graphify-out"


def git_head() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
            timeout=3,
        )
    except Exception:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def file_type_for(node: dict[str, Any]) -> str:
    kind = str(node.get("kind", "concept"))
    if kind == "document":
        return "document"
    return "concept"


def confidence_for(relation: str) -> str:
    if relation in {"contains", "references", "must_read", "agent_route"}:
        return "EXTRACTED"
    return "INFERRED"


def build_graphify_data(source_graph: dict[str, Any]) -> dict[str, Any]:
    nodes: list[dict[str, Any]] = []
    for node in source_graph["nodes"]:
        source_file = node.get("path", "")
        nodes.append(
            {
                "id": node["id"],
                "label": node.get("label", node["id"]),
                "file_type": file_type_for(node),
                "source_file": source_file,
                "kind": node.get("kind", "concept"),
                "group": node.get("group", ""),
                "keywords": node.get("keywords", []),
                "headings": node.get("headings", []),
                "norm_label": str(node.get("label", node["id"])).lower(),
                "community": node.get("group", node.get("kind", "concept")),
            }
        )

    links: list[dict[str, Any]] = []
    for edge in source_graph["edges"]:
        relation = str(edge["relation"])
        links.append(
            {
                "source": edge["source"],
                "target": edge["target"],
                "relation": relation,
                "confidence": confidence_for(relation),
                "confidence_score": 1.0 if confidence_for(relation) == "EXTRACTED" else 0.7,
                "_src": edge["source"],
                "_tgt": edge["target"],
            }
        )

    data: dict[str, Any] = {
        "directed": True,
        "multigraph": False,
        "graph": {
            "name": "SCAFFOLD deterministic docs graph",
            "source_schema": source_graph.get("schema"),
            "generated_by": "scratch/context_graph/generate_graphify_out_from_docs_graph.py",
        },
        "nodes": nodes,
        "links": links,
        "hyperedges": [],
    }
    head = git_head()
    if head:
        data["built_at_commit"] = head
    return data


def write_report(source_graph: dict[str, Any]) -> None:
    routes = sorted(
        (node for node in source_graph["nodes"] if node.get("kind") == "route"),
        key=lambda item: str(item.get("label", "")),
    )
    topics = sorted(
        (node for node in source_graph["nodes"] if node.get("kind") == "topic"),
        key=lambda item: str(item.get("label", "")),
    )
    lines = [
        "# SCAFFOLD Graphify Report",
        "",
        "This graph is generated from the deterministic SCAFFOLD docs graph.",
        "It is no-LLM, no-API-cost, and intended for agent context routing.",
        "",
        f"- Nodes: `{source_graph['node_count']}`",
        f"- Edges: `{source_graph['edge_count']}`",
        "- Source: `src/docs/50_LLM_WIKI/generated/scaffold_docs_graph.json`",
        "",
        "## Agent Routes",
        "",
    ]
    for route in routes:
        lines.append(f"- `{route['id']}`: {route['label']}")
    lines += ["", "## Topics", ""]
    for topic in topics:
        keywords = ", ".join(topic.get("keywords", []))
        lines.append(f"- {topic['label']}: {keywords}")
    lines += [
        "",
        "## Usage",
        "",
        "```powershell",
        "powershell -ExecutionPolicy Bypass -File scratch/context_graph/invoke_graphify.ps1 query \"post deploy evidence\"",
        "powershell -ExecutionPolicy Bypass -File scratch/context_graph/invoke_graphify.ps1 explain \"Live / Post-Deploy Acceptance\"",
        "```",
        "",
    ]
    (OUT / "GRAPH_REPORT.md").write_text("\n".join(lines), encoding="utf-8")


def write_wiki_index(source_graph: dict[str, Any]) -> None:
    wiki = OUT / "wiki"
    wiki.mkdir(parents=True, exist_ok=True)
    documents = sorted(
        (node for node in source_graph["nodes"] if node.get("kind") == "document"),
        key=lambda item: str(item.get("path", "")),
    )
    lines = [
        "# SCAFFOLD Graphify Wiki",
        "",
        "Generated from `src/docs/50_LLM_WIKI/generated/scaffold_docs_graph.json`.",
        "",
        "## Documents",
        "",
    ]
    for doc in documents:
        lines.append(f"- `{doc.get('path')}` - {doc.get('label')}")
    (wiki / "index.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    if not SOURCE.exists():
        raise SystemExit(f"missing source graph: {SOURCE}")
    source_graph = json.loads(SOURCE.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    graphify_data = build_graphify_data(source_graph)
    (OUT / "graph.json").write_text(json.dumps(graphify_data, ensure_ascii=False, indent=2), encoding="utf-8")
    write_report(source_graph)
    write_wiki_index(source_graph)
    print(f"wrote {OUT / 'graph.json'}")
    print(f"wrote {OUT / 'GRAPH_REPORT.md'}")
    print(f"wrote {OUT / 'wiki' / 'index.md'}")


if __name__ == "__main__":
    main()
