"""Build a lightweight local BM25-style context index for SCAFFOLD agents.

This is agent tooling only. It does not touch product RAG, Neon, Cloud Run, or
runtime application code.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
TOOL_DIR = ROOT / "scratch" / "agent_context_rag"
DEFAULT_CONFIG = TOOL_DIR / "sources.json"
DEFAULT_INDEX_DIR = TOOL_DIR / "index"
DEFAULT_INDEX = DEFAULT_INDEX_DIR / "bm25_index.json"

THAI_RE = re.compile(r"[\u0E00-\u0E7F]+")
LATIN_RE = re.compile(r"[a-z0-9][a-z0-9_./:+#-]*")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


@dataclass(frozen=True)
class SourceFile:
    path: Path
    rel_path: str


def load_config(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def discover_files(root: Path, config: dict[str, Any]) -> list[SourceFile]:
    seen: set[Path] = set()
    files: list[SourceFile] = []
    exclude_parts = {part.lower() for part in config.get("exclude_parts", [])}
    exclude_suffixes = {suffix.lower() for suffix in config.get("exclude_suffixes", [])}
    exclude_name_patterns = [
        re.compile(pattern, re.IGNORECASE)
        for pattern in config.get("exclude_name_patterns", [])
    ]
    for pattern in config["include"]:
        for path in root.glob(pattern):
            if not path.is_file():
                continue
            resolved = path.resolve()
            if resolved in seen:
                continue
            rel = resolved.relative_to(root)
            parts = {part.lower() for part in rel.parts}
            if exclude_parts.intersection(parts):
                continue
            if path.suffix.lower() in exclude_suffixes:
                continue
            rel_posix = rel.as_posix()
            if any(pattern.search(path.name) or pattern.search(rel_posix) for pattern in exclude_name_patterns):
                continue
            seen.add(resolved)
            files.append(SourceFile(path=resolved, rel_path=rel_posix))
    return sorted(files, key=lambda item: item.rel_path.lower())


def read_text(path: Path, config: dict[str, Any] | None = None) -> str:
    if path.suffix.lower() == ".pdf":
        return read_pdf_text(path, config or {})
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="replace")


def read_pdf_text(path: Path, config: dict[str, Any]) -> str:
    max_chars = int(config.get("max_pdf_chars", 120000))
    max_pages = int(config.get("max_pdf_pages", 80))
    header = [
        f"# PDF: {path.name}",
        f"Path: {path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.as_posix()}",
        f"Bytes: {path.stat().st_size}",
        "",
    ]
    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]
    except Exception as exc:
        return "\n".join(
            header
            + [
                "PDF text extraction unavailable.",
                f"Extractor error: {type(exc).__name__}",
                "This metadata-only chunk is still indexed for graph/routing discovery.",
            ]
        )

    try:
        reader = PdfReader(str(path))
        page_count = len(reader.pages)
        chunks: list[str] = [*header, f"Pages: {page_count}", ""]
        used = 0
        for page_index, page in enumerate(reader.pages[:max_pages], start=1):
            try:
                page_text = page.extract_text() or ""
            except Exception as exc:
                page_text = f"[page {page_index} extraction failed: {type(exc).__name__}]"
            if not page_text.strip():
                continue
            section = f"\n\n## PDF page {page_index}\n{page_text.strip()}"
            if used + len(section) > max_chars:
                chunks.append(f"\n\n[PDF text truncated at {max_chars} chars / {page_index - 1} pages]")
                break
            chunks.append(section)
            used += len(section)
        if len(reader.pages) > max_pages:
            chunks.append(f"\n\n[PDF page extraction capped at {max_pages} of {page_count} pages]")
        if used == 0:
            chunks.append("No extractable PDF text found; metadata only.")
        return "\n".join(chunks)
    except Exception as exc:
        return "\n".join(
            header
            + [
                "PDF text extraction failed.",
                f"Extractor error: {type(exc).__name__}: {exc}",
                "This metadata-only chunk is still indexed for graph/routing discovery.",
            ]
        )


def chunk_text(
    source: SourceFile,
    text: str,
    *,
    max_chars: int,
    overlap: int,
) -> list[dict[str, Any]]:
    lines = text.splitlines()
    chunks: list[dict[str, Any]] = []
    current: list[str] = []
    current_start = 1
    heading = ""

    def flush(end_line: int) -> None:
        nonlocal current, current_start
        body = "\n".join(current).strip()
        if not body:
            current = []
            current_start = end_line + 1
            return
        chunks.append(
            {
                "id": stable_id(source.rel_path, len(chunks)),
                "path": source.rel_path,
                "heading": heading,
                "start_line": current_start,
                "end_line": end_line,
                "text": body,
                "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
            }
        )
        if overlap > 0 and len(body) > overlap:
            tail = body[-overlap:]
            current = [tail]
            current_start = max(current_start, end_line)
        else:
            current = []
            current_start = end_line + 1

    for line_no, line in enumerate(lines, start=1):
        match = HEADING_RE.match(line)
        if match:
            heading = match.group(2).strip()
            if current and sum(len(part) + 1 for part in current) >= max_chars // 3:
                flush(line_no - 1)
        if not current:
            current_start = line_no
        current.append(line)
        if sum(len(part) + 1 for part in current) >= max_chars:
            flush(line_no)
    if current:
        flush(len(lines))
    return chunks


def stable_id(rel_path: str, index: int) -> str:
    digest = hashlib.sha1(f"{rel_path}:{index}".encode("utf-8")).hexdigest()[:10]
    return f"ctx_{digest}_{index:04d}"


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


def build_index(root: Path, config_path: Path, index_path: Path) -> dict[str, Any]:
    config = load_config(config_path)
    files = discover_files(root, config)
    max_chars = int(config.get("max_chunk_chars", 1600))
    overlap = int(config.get("chunk_overlap_chars", 180))

    chunks: list[dict[str, Any]] = []
    for source in files:
        text = read_text(source.path, config)
        if not text.strip():
            continue
        chunks.extend(chunk_text(source, text, max_chars=max_chars, overlap=overlap))

    doc_freq: Counter[str] = Counter()
    chunk_terms: list[dict[str, int]] = []
    total_terms = 0
    for chunk in chunks:
        term_counts = Counter(tokenize(chunk["text"]))
        chunk_terms.append(dict(term_counts))
        total_terms += sum(term_counts.values())
        doc_freq.update(term_counts.keys())

    index = {
        "version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "sources": [{"path": source.rel_path,
                     "sha256": hashlib.sha256(source.path.read_bytes()).hexdigest()}
                    for source in files],
        "config": config,
        "stats": {
            "file_count": len(files),
            "chunk_count": len(chunks),
            "token_count": total_terms,
            "avg_doc_len": (total_terms / len(chunks)) if chunks else 0.0,
        },
        "chunks": chunks,
        "doc_freq": dict(doc_freq),
        "chunk_terms": chunk_terms,
    }
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    return index


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the SCAFFOLD agent context index.")
    parser.add_argument("--root", default=str(ROOT), help="Repository root.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="Source config JSON.")
    parser.add_argument("--index", default=str(DEFAULT_INDEX), help="Output index JSON.")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    index = build_index(root, Path(args.config).resolve(), Path(args.index).resolve())
    stats = index["stats"]
    print(
        "Built agent context index: "
        f"{stats['file_count']} files, {stats['chunk_count']} chunks, "
        f"{stats['token_count']} terms -> {Path(args.index).resolve()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
