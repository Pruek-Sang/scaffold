"""Knowledge discovery and deterministic chunking for SCAFFOLD RAG."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_KNOWLEDGE_ROOT = REPO_ROOT / "src" / "RAG Knowledge"
ALLOWED_EXTENSIONS = {".md", ".json", ".yaml", ".yml", ".txt"}
EXCLUDED_PATH_PARTS = {"qa"}
EXCLUDED_NAME_PREFIXES = ("SCAFFOLD_House_Builder_RAG_Knowledge_Base_Handoff",)
MAX_CHUNK_CHARS = 1_800
CHUNK_OVERLAP_CHARS = 160


@dataclass(frozen=True)
class KnowledgeDocument:
    """A curated source document loaded from the RAG Knowledge folder."""

    source_key: str
    source_path: str
    title: str
    source_type: str
    discipline: str | None
    content: str
    content_hash: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class KnowledgeChunk:
    """A deterministic source chunk ready for DB ingestion."""

    source_key: str
    chunk_key: str
    chunk_index: int
    content: str
    content_hash: str
    token_estimate: int
    metadata: dict[str, Any] = field(default_factory=dict)


def resolve_knowledge_root(root: str | Path | None = None) -> Path:
    """Resolve the knowledge root from a user path or the repository default."""

    if root is None:
        return DEFAULT_KNOWLEDGE_ROOT
    path = Path(root)
    if not path.is_absolute():
        path = REPO_ROOT / path
    return path


def build_knowledge_chunks(root: str | Path | None = None) -> tuple[list[KnowledgeDocument], list[KnowledgeChunk]]:
    """Load, classify, and chunk all curated RAG knowledge documents."""

    root_path = resolve_knowledge_root(root)
    documents = load_knowledge_documents(root_path)
    chunks: list[KnowledgeChunk] = []
    for document in documents:
        chunks.extend(chunk_document(document))
    return documents, chunks


def load_knowledge_documents(root: str | Path | None = None) -> list[KnowledgeDocument]:
    """Return curated knowledge files, excluding eval data and handoff artifacts."""

    root_path = resolve_knowledge_root(root)
    if not root_path.exists():
        raise FileNotFoundError(f"RAG knowledge root not found: {root_path}")

    documents: list[KnowledgeDocument] = []
    for path in sorted(root_path.rglob("*")):
        if not _should_ingest(path, root_path):
            continue
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            continue
        rel_path = path.relative_to(REPO_ROOT).as_posix()
        source_key = _source_key(path)
        metadata = {
            "extension": path.suffix.lower(),
            "file_name": path.name,
            "relative_path": rel_path,
            "source_number": _source_number(path.name),
        }
        documents.append(
            KnowledgeDocument(
                source_key=source_key,
                source_path=rel_path,
                title=_title_from_content(path, content),
                source_type=_source_type(path.name),
                discipline=_discipline_for(path.name, content),
                content=content,
                content_hash=_sha256(content),
                metadata=metadata,
            )
        )
    return documents


def chunk_document(document: KnowledgeDocument) -> list[KnowledgeChunk]:
    """Split one document into stable chunks preserving headings as context."""

    sections = _split_sections(document.content)
    chunks: list[KnowledgeChunk] = []
    buffer = ""
    for section in sections:
        if not buffer:
            buffer = section
            continue
        if len(buffer) + len(section) + 2 <= MAX_CHUNK_CHARS:
            buffer = f"{buffer}\n\n{section}"
            continue
        chunks.extend(_flush_chunk(document, buffer, len(chunks)))
        buffer = _overlap_tail(buffer) + section
    if buffer:
        chunks.extend(_flush_chunk(document, buffer, len(chunks)))
    return chunks


def _flush_chunk(document: KnowledgeDocument, text: str, index: int) -> list[KnowledgeChunk]:
    clean = re.sub(r"\n{3,}", "\n\n", text.strip())
    if not clean:
        return []
    return [
        KnowledgeChunk(
            source_key=document.source_key,
            chunk_key=f"{document.source_key}:{index:04d}",
            chunk_index=index,
            content=clean,
            content_hash=_sha256(clean),
            token_estimate=max(1, len(clean) // 4),
            metadata={
                "title": document.title,
                "source_path": document.source_path,
                "source_type": document.source_type,
                "discipline": document.discipline,
            },
        )
    ]


def _split_sections(content: str) -> list[str]:
    if "\n#" in content or content.startswith("#"):
        parts = re.split(r"(?m)(?=^#{1,4}\s+)", content)
    else:
        parts = re.split(r"\n\s*\n", content)
    sections: list[str] = []
    for part in parts:
        clean = part.strip()
        if not clean:
            continue
        if len(clean) <= MAX_CHUNK_CHARS:
            sections.append(clean)
            continue
        sections.extend(_split_long_text(clean))
    return sections


def _split_long_text(text: str) -> Iterable[str]:
    start = 0
    while start < len(text):
        end = min(start + MAX_CHUNK_CHARS, len(text))
        if end < len(text):
            boundary = max(text.rfind("\n", start, end), text.rfind(". ", start, end))
            if boundary > start + 400:
                end = boundary + 1
        yield text[start:end].strip()
        start = max(end - CHUNK_OVERLAP_CHARS, end)


def _overlap_tail(text: str) -> str:
    if len(text) <= CHUNK_OVERLAP_CHARS:
        return text + "\n\n"
    return text[-CHUNK_OVERLAP_CHARS:].lstrip() + "\n\n"


def _should_ingest(path: Path, root: Path) -> bool:
    if not path.is_file() or path.suffix.lower() not in ALLOWED_EXTENSIONS:
        return False
    rel_parts = {part.lower() for part in path.relative_to(root).parts[:-1]}
    if EXCLUDED_PATH_PARTS.intersection(rel_parts):
        return False
    return not any(path.name.startswith(prefix) for prefix in EXCLUDED_NAME_PREFIXES)


def _source_key(path: Path) -> str:
    rel = path.relative_to(DEFAULT_KNOWLEDGE_ROOT) if path.is_relative_to(DEFAULT_KNOWLEDGE_ROOT) else path.name
    raw = re.sub(r"[^a-zA-Z0-9]+", "_", str(rel)).strip("_").lower()
    digest = hashlib.sha1(str(path).encode("utf-8")).hexdigest()[:8]
    return f"rag_{raw[:120]}_{digest}"


def _title_from_content(path: Path, content: str) -> str:
    match = re.search(r"(?m)^#\s+(.+)$", content)
    if match:
        return match.group(1).strip()
    return path.stem.replace("_", " ").replace("-", " ").strip().title()


def _source_type(name: str) -> str:
    lower = name.lower()
    if "catalog" in lower or lower.endswith(".json"):
        return "catalog"
    if "formula" in lower:
        return "formula_reference"
    if "validation" in lower or "rule" in lower:
        return "validation_policy"
    if "assumption" in lower:
        return "assumption_policy"
    if "quality" in lower:
        return "quality_gate"
    if "glossary" in lower:
        return "glossary"
    if "jurisdiction" in lower:
        return "jurisdiction_profile"
    return "knowledge"


def _discipline_for(name: str, content: str) -> str | None:
    haystack = f"{name}\n{content[:2000]}".lower()
    discipline_terms = {
        "architecture": ("architecture", "room", "window", "door", "style", "ห้อง", "บ้าน", "หลังคา"),
        "sanitary": ("sanitary", "plumbing", "water", "septic", "toilet", "ประปา", "สุขาภิบาล"),
        "civil": ("civil", "soil", "foundation", "concrete", "bearing", "โครงสร้าง", "ฐานราก"),
        "electrical": ("electrical", "breaker", "cable", "rcd", "ไฟฟ้า", "วงจร"),
        "hvac": ("hvac", "btu", "air", "cooling", "แอร์", "ปรับอากาศ"),
        "documents": ("document", "handoff", "export", "boq", "เอกสาร"),
    }
    for discipline, terms in discipline_terms.items():
        if any(term in haystack for term in terms):
            return discipline
    return None


def _source_number(name: str) -> str | None:
    match = re.match(r"^(\d{2})_", name)
    return match.group(1) if match else None


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
