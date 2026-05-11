"""Database-backed RAG ingestion and retrieval service."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

from sqlalchemy import delete, func, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.rag import RagChunk, RagRetrievalLog, RagSource
from src.ai.rag.brief_contract import map_brief_text
from src.ai.rag.corpus import KnowledgeChunk, build_knowledge_chunks
from src.ai.rag.embeddings import (
    DeterministicEmbeddingProvider,
    EmbeddingProvider,
    GoogleEmbeddingProvider,
    vector_literal,
)
from src.ai.rag.golden_eval import GoldenCase, load_golden_cases


EmbeddingMode = Literal["none", "deterministic", "google"]


@dataclass(frozen=True)
class RagIngestionResult:
    """Summary returned after dry-run or DB ingestion."""

    source_count: int
    chunk_count: int
    embedded_chunk_count: int = 0
    source_paths: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RagChunkHit:
    """One retrieved chunk with citation metadata."""

    chunk_id: uuid.UUID
    chunk_key: str
    content: str
    score: float
    source_key: str
    source_path: str
    title: str
    source_type: str
    discipline: str | None
    metadata: dict[str, Any]


@dataclass(frozen=True)
class RagRetrievalResult:
    """Retrieval result plus audit metadata."""

    query: str
    hits: list[RagChunkHit]
    mode: str
    latency_ms: int


@dataclass(frozen=True)
class RagStatus:
    """Current RAG corpus and embedding readiness."""

    source_count: int
    chunk_count: int
    embedded_chunk_count: int
    embedding_models: dict[str, int]


@dataclass(frozen=True)
class RagGoldenEvalCaseResult:
    """One lightweight golden case evaluation result."""

    id: str
    intent: str
    passed: bool
    retrieval_expected: list[str]
    retrieval_matched: list[str]
    mapping_expected: dict[str, str]
    mapping_matched: dict[str, bool]
    must_ask_expected: list[str]
    must_ask_matched: list[str]


@dataclass(frozen=True)
class RagGoldenEvalResult:
    """Summary of golden RAG QA run."""

    case_count: int
    passed_count: int
    failed_count: int
    cases: list[RagGoldenEvalCaseResult]


class RagService:
    """Thin DB service for curated knowledge ingestion and retrieval."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    def dry_run(self, knowledge_root: str | None = None) -> RagIngestionResult:
        documents, chunks = build_knowledge_chunks(knowledge_root or settings.RAG_KNOWLEDGE_ROOT)
        return RagIngestionResult(
            source_count=len(documents),
            chunk_count=len(chunks),
            source_paths=[document.source_path for document in documents],
        )

    async def status(self) -> RagStatus:
        """Return corpus and embedding coverage without mutating data."""

        row = (
            await self.db.execute(
                text(
                    """
                    SELECT
                      (SELECT count(*) FROM bim.rag_sources WHERE is_active = true) AS source_count,
                      (SELECT count(*) FROM bim.rag_chunks) AS chunk_count,
                      (SELECT count(*) FROM bim.rag_chunks WHERE embedding IS NOT NULL) AS embedded_chunk_count
                    """
                )
            )
        ).mappings().one()
        model_rows = (
            await self.db.execute(
                text(
                    """
                    SELECT embedding_model, count(*) AS chunk_count
                    FROM bim.rag_chunks
                    WHERE embedding_model IS NOT NULL
                    GROUP BY embedding_model
                    ORDER BY embedding_model
                    """
                )
            )
        ).mappings().all()
        return RagStatus(
            source_count=int(row["source_count"] or 0),
            chunk_count=int(row["chunk_count"] or 0),
            embedded_chunk_count=int(row["embedded_chunk_count"] or 0),
            embedding_models={
                str(item["embedding_model"]): int(item["chunk_count"] or 0)
                for item in model_rows
            },
        )

    async def ingest(
        self,
        *,
        knowledge_root: str | None = None,
        embedding_mode: EmbeddingMode = "none",
    ) -> RagIngestionResult:
        documents, chunks = build_knowledge_chunks(knowledge_root or settings.RAG_KNOWLEDGE_ROOT)
        provider = _provider_for_mode(embedding_mode)
        chunks_by_source: dict[str, list[KnowledgeChunk]] = {}
        for chunk in chunks:
            chunks_by_source.setdefault(chunk.source_key, []).append(chunk)

        embedded_count = 0
        for document in documents:
            source_id = await self._upsert_source(document)
            await self.db.execute(delete(RagChunk).where(RagChunk.source_id == source_id))
            document_chunks = chunks_by_source.get(document.source_key, [])
            embeddings: list[list[float] | None] = [None] * len(document_chunks)
            if provider is not None and document_chunks:
                vectors = await provider.embed(
                    [chunk.content for chunk in document_chunks],
                    task="document",
                )
                embeddings = vectors  # type: ignore[assignment]
            for chunk, embedding in zip(document_chunks, embeddings):
                chunk_id = await self._insert_chunk(source_id, chunk)
                if embedding is not None and provider is not None:
                    await self._set_chunk_embedding(chunk_id, embedding, provider)
                    embedded_count += 1

        await self.db.commit()
        return RagIngestionResult(
            source_count=len(documents),
            chunk_count=len(chunks),
            embedded_chunk_count=embedded_count,
            source_paths=[document.source_path for document in documents],
        )

    async def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        intent: str | None = None,
        source_type: str | None = None,
        discipline: str | None = None,
        project_id: uuid.UUID | None = None,
        user_id: uuid.UUID | None = None,
        embedding_mode: EmbeddingMode = "none",
    ) -> RagRetrievalResult:
        started = time.perf_counter()
        provider = _provider_for_mode(embedding_mode)
        if provider is not None:
            hits = await self._vector_search(
                query,
                provider=provider,
                top_k=top_k,
                source_type=source_type,
                discipline=discipline,
            )
            mode = "vector"
            if not hits:
                hits = await self._keyword_search(
                    query,
                    top_k=top_k,
                    source_type=source_type,
                    discipline=discipline,
                )
                mode = "keyword_fallback"
        else:
            hits = await self._keyword_search(
                query,
                top_k=top_k,
                source_type=source_type,
                discipline=discipline,
            )
            mode = "keyword"
        latency_ms = int((time.perf_counter() - started) * 1000)
        await self._log_retrieval(
            query=query,
            intent=intent,
            top_k=top_k,
            filters={"source_type": source_type, "discipline": discipline, "embedding_mode": embedding_mode},
            hits=hits,
            latency_ms=latency_ms,
            project_id=project_id,
            user_id=user_id,
        )
        await self.db.commit()
        return RagRetrievalResult(query=query, hits=hits, mode=mode, latency_ms=latency_ms)

    async def run_golden_eval(
        self,
        *,
        top_k: int = 5,
        max_cases: int | None = None,
        embedding_mode: EmbeddingMode = "none",
    ) -> RagGoldenEvalResult:
        """Run curated golden cases through retrieval and deterministic mapping."""

        selected_cases = load_golden_cases()
        if max_cases is not None:
            selected_cases = selected_cases[:max(0, max_cases)]

        case_results: list[RagGoldenEvalCaseResult] = []
        for case in selected_cases:
            retrieval = await self.search(
                case.input,
                top_k=top_k,
                intent=case.intent,
                embedding_mode=embedding_mode,
            )
            mapping = map_brief_text(case.input) if case.intent == "brief_mapping" else None
            case_results.append(_evaluate_case(case, retrieval, mapping))

        passed_count = sum(1 for result in case_results if result.passed)
        return RagGoldenEvalResult(
            case_count=len(case_results),
            passed_count=passed_count,
            failed_count=len(case_results) - passed_count,
            cases=case_results,
        )

    async def _upsert_source(self, document: Any) -> uuid.UUID:
        stmt = (
            insert(RagSource)
            .values(
                source_key=document.source_key,
                source_path=document.source_path,
                title=document.title,
                source_type=document.source_type,
                discipline=document.discipline,
                review_status="curated",
                content_hash=document.content_hash,
                source_metadata=document.metadata,
                is_active=True,
            )
            .on_conflict_do_update(
                index_elements=[RagSource.source_key],
                set_={
                    "source_path": document.source_path,
                    "title": document.title,
                    "source_type": document.source_type,
                    "discipline": document.discipline,
                    "content_hash": document.content_hash,
                    "metadata": document.metadata,
                    "is_active": True,
                    "updated_at": func.now(),
                },
            )
            .returning(RagSource.id)
        )
        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def _insert_chunk(self, source_id: uuid.UUID, chunk: KnowledgeChunk) -> uuid.UUID:
        stmt = (
            insert(RagChunk)
            .values(
                source_id=source_id,
                chunk_key=chunk.chunk_key,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                token_estimate=chunk.token_estimate,
                chunk_metadata=chunk.metadata,
                content_hash=chunk.content_hash,
            )
            .returning(RagChunk.id)
        )
        result = await self.db.execute(stmt)
        return result.scalar_one()

    async def _set_chunk_embedding(
        self,
        chunk_id: uuid.UUID,
        embedding: list[float],
        provider: EmbeddingProvider,
    ) -> None:
        await self.db.execute(
            text(
                """
                UPDATE bim.rag_chunks
                SET embedding = CAST(:embedding AS vector),
                    embedding_model = :embedding_model,
                    embedding_dim = :embedding_dim
                WHERE id = :chunk_id
                """
            ),
            {
                "embedding": vector_literal(embedding),
                "embedding_model": provider.model,
                "embedding_dim": provider.dimensions,
                "chunk_id": chunk_id,
            },
        )

    async def _vector_search(
        self,
        query: str,
        *,
        provider: EmbeddingProvider,
        top_k: int,
        source_type: str | None,
        discipline: str | None,
    ) -> list[RagChunkHit]:
        query_embedding = (await provider.embed([query], task="query"))[0]
        sql, params = _base_select(
            order_by="c.embedding <=> CAST(:embedding AS vector)",
            limit=top_k,
            source_type=source_type,
            discipline=discipline,
            extra_where=["c.embedding IS NOT NULL"],
            score_sql="1 - (c.embedding <=> CAST(:embedding AS vector))",
        )
        params["embedding"] = vector_literal(query_embedding)
        rows = (await self.db.execute(text(sql), params)).mappings().all()
        return [_hit_from_row(row) for row in rows]

    async def _keyword_search(
        self,
        query: str,
        *,
        top_k: int,
        source_type: str | None,
        discipline: str | None,
    ) -> list[RagChunkHit]:
        tokens = _query_tokens(query)
        if not tokens:
            return []
        score_parts: list[str] = []
        where_parts: list[str] = []
        params: dict[str, Any] = {}
        for index, token in enumerate(tokens[:8]):
            key = f"token_{index}"
            params[key] = f"%{token}%"
            score_parts.append(f"CASE WHEN lower(c.content) LIKE :{key} THEN 1 ELSE 0 END")
            where_parts.append(f"lower(c.content) LIKE :{key}")
        sql, base_params = _base_select(
            order_by="score DESC, s.source_path ASC, c.chunk_index ASC",
            limit=top_k,
            source_type=source_type,
            discipline=discipline,
            extra_where=[f"({' OR '.join(where_parts)})"],
            score_sql=" + ".join(score_parts),
        )
        base_params.update(params)
        rows = (await self.db.execute(text(sql), base_params)).mappings().all()
        return [_hit_from_row(row) for row in rows]

    async def _log_retrieval(
        self,
        *,
        query: str,
        intent: str | None,
        top_k: int,
        filters: dict[str, Any],
        hits: list[RagChunkHit],
        latency_ms: int,
        project_id: uuid.UUID | None,
        user_id: uuid.UUID | None,
    ) -> None:
        self.db.add(
            RagRetrievalLog(
                user_id=user_id,
                project_id=project_id,
                query_text=query,
                intent=intent,
                top_k=top_k,
                filters=filters,
                retrieved_chunks=[
                    {
                        "chunk_id": str(hit.chunk_id),
                        "chunk_key": hit.chunk_key,
                        "source_path": hit.source_path,
                        "score": hit.score,
                    }
                    for hit in hits
                ],
                latency_ms=latency_ms,
            )
        )


def _provider_for_mode(mode: EmbeddingMode) -> EmbeddingProvider | None:
    if mode == "none":
        return None
    if mode == "deterministic":
        return DeterministicEmbeddingProvider(dimensions=settings.RAG_EMBEDDING_DIM)
    if mode == "google":
        return GoogleEmbeddingProvider(
            model=settings.RAG_EMBEDDING_MODEL,
            dimensions=settings.RAG_EMBEDDING_DIM,
        )
    raise ValueError(f"Unsupported embedding mode: {mode}")


def _evaluate_case(
    case: GoldenCase,
    retrieval: RagRetrievalResult,
    mapping: Any | None,
) -> RagGoldenEvalCaseResult:
    hit_paths = [hit.source_path for hit in retrieval.hits]
    retrieval_matched = [
        expected
        for expected in case.expected_retrieval
        if any(path.endswith(expected) for path in hit_paths)
    ]
    mapping_matched: dict[str, bool] = {}
    unresolved: list[str] = []
    if mapping is not None:
        catalog = mapping.mapping.get("catalog", {})
        unresolved = list(mapping.unresolved)
        for key, value in case.expected_mapping.items():
            mapping_matched[key] = catalog.get(key) == value

    must_ask_matched = [field for field in case.must_ask if field in unresolved]
    retrieval_ok = len(retrieval_matched) == len(case.expected_retrieval)
    mapping_ok = all(mapping_matched.values()) if mapping_matched else True
    must_ask_ok = len(must_ask_matched) == len(case.must_ask) if case.must_ask else True
    return RagGoldenEvalCaseResult(
        id=case.id,
        intent=case.intent,
        passed=retrieval_ok and mapping_ok and must_ask_ok,
        retrieval_expected=case.expected_retrieval,
        retrieval_matched=retrieval_matched,
        mapping_expected=case.expected_mapping,
        mapping_matched=mapping_matched,
        must_ask_expected=case.must_ask,
        must_ask_matched=must_ask_matched,
    )


def _base_select(
    *,
    order_by: str,
    limit: int,
    source_type: str | None,
    discipline: str | None,
    extra_where: list[str],
    score_sql: str,
) -> tuple[str, dict[str, Any]]:
    where = ["s.is_active = true", *extra_where]
    params: dict[str, Any] = {"limit": limit}
    if source_type is not None:
        where.append("s.source_type = :source_type")
        params["source_type"] = source_type
    if discipline is not None:
        where.append("s.discipline = :discipline")
        params["discipline"] = discipline
    sql = f"""
        SELECT
            c.id AS chunk_id,
            c.chunk_key,
            c.content,
            c.metadata AS metadata,
            s.source_key,
            s.source_path,
            s.title,
            s.source_type,
            s.discipline,
            ({score_sql})::float AS score
        FROM bim.rag_chunks c
        JOIN bim.rag_sources s ON s.id = c.source_id
        WHERE {' AND '.join(where)}
        ORDER BY {order_by}
        LIMIT :limit
    """
    return sql, params


def _hit_from_row(row: Any) -> RagChunkHit:
    return RagChunkHit(
        chunk_id=row["chunk_id"],
        chunk_key=row["chunk_key"],
        content=row["content"],
        score=float(row["score"] or 0.0),
        source_key=row["source_key"],
        source_path=row["source_path"],
        title=row["title"],
        source_type=row["source_type"],
        discipline=row["discipline"],
        metadata=dict(row["metadata"] or {}),
    )


def _query_tokens(query: str) -> list[str]:
    lowered = query.lower()
    tokens = re_split_tokens(lowered)
    return [token for token in tokens if len(token) >= 2]


def re_split_tokens(text_value: str) -> list[str]:
    import re

    return re.findall(r"[\wก-๙]+", text_value, flags=re.UNICODE)
