"""RAG ingestion and retrieval endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Any

from app.auth.dependencies import get_current_user, require_role
from app.core.database import get_db
from app.models.admin import User
from app.schemas.rag import (
    RagCitation,
    RagGoldenEvalCaseResponse,
    RagGoldenEvalRequest,
    RagGoldenEvalResponse,
    RagIngestRequest,
    RagIngestResponse,
    RagSearchHit,
    RagSearchRequest,
    RagSearchResponse,
    RagStatusResponse,
)
from app.services.rag import RagService

router = APIRouter(prefix="/rag", tags=["RAG"])


@router.get("/status", response_model=RagStatusResponse)
async def get_rag_status(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RagStatusResponse:
    status_result = await RagService(db).status()
    return RagStatusResponse(
        source_count=status_result.source_count,
        chunk_count=status_result.chunk_count,
        embedded_chunk_count=status_result.embedded_chunk_count,
        embedding_models=status_result.embedding_models,
        vector_ready=status_result.embedded_chunk_count > 0,
    )


@router.post("/ingest/dry-run", response_model=RagIngestResponse)
async def dry_run_rag_ingest(
    payload: RagIngestRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer")),
) -> RagIngestResponse:
    result = RagService(db).dry_run(payload.knowledge_root)
    return RagIngestResponse(**result.__dict__)


@router.post("/ingest", response_model=RagIngestResponse)
async def ingest_rag_knowledge(
    payload: RagIngestRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer")),
) -> RagIngestResponse:
    try:
        result = await RagService(db).ingest(
            knowledge_root=payload.knowledge_root,
            embedding_mode=payload.embedding_mode,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return RagIngestResponse(**result.__dict__)


@router.post("/search", response_model=RagSearchResponse)
async def search_rag_knowledge(
    payload: RagSearchRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RagSearchResponse:
    try:
        result = await RagService(db).search(
            payload.query,
            top_k=payload.top_k,
            intent=payload.intent,
            source_type=payload.source_type,
            discipline=payload.discipline,
            project_id=payload.project_id,
            user_id=current_user.id,
            embedding_mode=payload.embedding_mode,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return RagSearchResponse(
        query=result.query,
        mode=result.mode,
        latency_ms=result.latency_ms,
        hits=[
            RagSearchHit(
                citation=_citation_from_hit(hit),
                content=hit.content,
            )
            for hit in result.hits
        ],
    )


@router.post("/eval/golden", response_model=RagGoldenEvalResponse)
async def run_rag_golden_eval(
    payload: RagGoldenEvalRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer")),
) -> RagGoldenEvalResponse:
    try:
        result = await RagService(db).run_golden_eval(
            top_k=payload.top_k,
            max_cases=payload.max_cases,
            embedding_mode=payload.embedding_mode,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return RagGoldenEvalResponse(
        case_count=result.case_count,
        passed_count=result.passed_count,
        failed_count=result.failed_count,
        cases=[RagGoldenEvalCaseResponse(**case.__dict__) for case in result.cases],
    )


def _citation_from_hit(hit: Any) -> RagCitation:
    return RagCitation(
        chunk_id=hit.chunk_id,
        chunk_key=hit.chunk_key,
        source_key=hit.source_key,
        source_path=hit.source_path,
        title=hit.title,
        source_type=hit.source_type,
        discipline=hit.discipline,
        score=hit.score,
        metadata=hit.metadata,
    )
