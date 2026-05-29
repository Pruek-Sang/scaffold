"""Query the local SCAFFOLD agent context index and print a context pack."""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
TOOL_DIR = ROOT / "scratch" / "agent_context_rag"
DEFAULT_INDEX = TOOL_DIR / "index" / "bm25_index.json"
BUILD_SCRIPT = TOOL_DIR / "build_index.py"

THAI_RE = re.compile(r"[\u0E00-\u0E7F]+")
LATIN_RE = re.compile(r"[a-z0-9][a-z0-9_./:+#-]*")


def ensure_index(index_path: Path) -> None:
    if index_path.exists():
        return
    subprocess.run(
        [sys.executable, str(BUILD_SCRIPT), "--index", str(index_path)],
        cwd=str(ROOT),
        check=True,
    )


def load_index(index_path: Path) -> dict[str, Any]:
    return json.loads(index_path.read_text(encoding="utf-8"))


def tokenize(text: str) -> list[str]:
    normalized = text.lower().replace("_", " ").replace("-", " ")
    tokens: list[str] = LATIN_RE.findall(normalized)
    for thai_span in THAI_RE.findall(normalized):
        tokens.extend(thai_ngrams(thai_span))
    return [token for token in tokens if len(token) > 1]


def thai_ngrams(value: str) -> list[str]:
    clean = re.sub(r"\s+", "", value)
    if len(clean) <= 1:
        return []
    grams: list[str] = []
    if len(clean) <= 12:
        grams.append(clean)
    for size in (2, 3, 4):
        if len(clean) >= size:
            grams.extend(clean[index : index + size] for index in range(len(clean) - size + 1))
    return grams


def bm25_scores(index: dict[str, Any], query: str, *, k1: float = 1.5, b: float = 0.75) -> list[tuple[int, float]]:
    query_terms = Counter(tokenize(query))
    if not query_terms:
        return []
    doc_freq: dict[str, int] = {key: int(value) for key, value in index["doc_freq"].items()}
    chunk_terms: list[dict[str, int]] = index["chunk_terms"]
    chunk_count = max(1, len(chunk_terms))
    avg_doc_len = float(index["stats"].get("avg_doc_len") or 1.0)

    scores: list[tuple[int, float]] = []
    for chunk_index, terms in enumerate(chunk_terms):
        doc_len = sum(int(value) for value in terms.values()) or 1
        score = 0.0
        for term, query_weight in query_terms.items():
            freq = int(terms.get(term, 0))
            if freq == 0:
                continue
            df = doc_freq.get(term, 0)
            idf = math.log(1 + (chunk_count - df + 0.5) / (df + 0.5))
            denom = freq + k1 * (1 - b + b * doc_len / avg_doc_len)
            score += query_weight * idf * (freq * (k1 + 1) / denom)
        if score > 0:
            scores.append((chunk_index, score))
    return sorted(scores, key=lambda item: item[1], reverse=True)


def trim_excerpt(text: str, max_chars: int) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= max_chars:
        return clean
    return clean[: max_chars - 3].rstrip() + "..."


def format_pack(index: dict[str, Any], query: str, results: list[tuple[int, float]], *, top_k: int, budget: int) -> str:
    chunks = index["chunks"]
    selected = results[:top_k]
    if not selected:
        return f"CONTEXT_PACK\nQuery: {query}\n\nNo matching chunks found.\n"

    per_excerpt = max(300, budget // max(1, len(selected)))
    lines = [
        "CONTEXT_PACK",
        f"Query: {query}",
        f"Index: {index['stats']['file_count']} files, {index['stats']['chunk_count']} chunks",
        "",
        "Top Sources:",
    ]
    required_reads: list[str] = []
    for rank, (chunk_index, score) in enumerate(selected, start=1):
        chunk = chunks[chunk_index]
        path = chunk["path"]
        if path not in required_reads:
            required_reads.append(path)
        heading = chunk.get("heading") or "(no heading)"
        lines.extend(
            [
                f"{rank}. path: {path}:{chunk['start_line']}",
                f"   score: {score:.3f}",
                f"   heading: {heading}",
                f"   chunk_id: {chunk['id']}",
                f"   excerpt: {trim_excerpt(chunk['text'], per_excerpt)}",
                "",
            ]
        )
    lines.append("Required Reads:")
    for path in required_reads:
        lines.append(f"- {path}")
    lines.extend(
        [
            "",
            "Agent Instruction:",
            "- Read the listed sources before planning or editing.",
            "- Include these chunk_ids/source paths in CONTEXT_RECEIPT.",
            "- If the task also changes code, run CodeGraph for impacted symbols.",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Query the SCAFFOLD agent context index.")
    parser.add_argument("query", help="Task or question to retrieve context for.")
    parser.add_argument("--index", default=str(DEFAULT_INDEX), help="Index JSON path.")
    parser.add_argument("--top-k", type=int, default=10, help="Number of chunks to return.")
    parser.add_argument("--budget", type=int, default=4000, help="Approximate excerpt character budget.")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON instead of text.")
    args = parser.parse_args()

    index_path = Path(args.index).resolve()
    ensure_index(index_path)
    index = load_index(index_path)
    results = bm25_scores(index, args.query)
    selected = results[: args.top_k]

    if args.json:
        chunks = index["chunks"]
        payload = {
            "query": args.query,
            "stats": index["stats"],
            "results": [
                {
                    "rank": rank,
                    "score": score,
                    **chunks[chunk_index],
                    "excerpt": trim_excerpt(chunks[chunk_index]["text"], max(300, args.budget // max(1, len(selected)))),
                }
                for rank, (chunk_index, score) in enumerate(selected, start=1)
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(format_pack(index, args.query, results, top_k=args.top_k, budget=args.budget), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
