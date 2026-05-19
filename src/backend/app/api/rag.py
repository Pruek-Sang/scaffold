"""RAG ingestion and retrieval endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Any

from app.auth.dependencies import get_current_user, require_role
from app.core.config import settings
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
from app.services.rag import RagClient, RagClientError, RagService

router = APIRouter(prefix="/rag", tags=["RAG"])

# ---------------------------------------------------------------------------
# Singleton RagClient — created once and reused across requests.
# Recursive safety: _get_rag_client_singleton() returns None unless both:
#   - APP_RUNTIME_ROLE == "gateway"  (standalone RAG never proxies outward)
#   - RAG_SERVICE_URL is non-empty   (explicitly configured downstream RAG)
# This is authoritative — even if a stale RAG_SERVICE_URL survives on a
# rag-role process (e.g. from old CD env), the code refuses to create a
# RagClient. See APP_RUNTIME_ROLE validator in config.py.
# ---------------------------------------------------------------------------
_rag_client_instance: RagClient | None = None


def _get_rag_client_singleton() -> RagClient | None:
    """Return a singleton RagClient if configured and role is ``gateway``.

    Returns None (preserving in-process RagService path) when:
    - ``APP_RUNTIME_ROLE != "gateway"`` (e.g. standalone RAG service)
    - ``RAG_SERVICE_URL`` is empty (local/dev/standalone-rag)

    Role enforcement is authoritative: even a stale RAG_SERVICE_URL on a
    rag-role process will NOT create an outward-proxying RagClient.
    """
    global _rag_client_instance
    if (
        _rag_client_instance is None
        and settings.APP_RUNTIME_ROLE == "gateway"
        and settings.RAG_SERVICE_URL
    ):
        _rag_client_instance = RagClient(
            service_url=settings.RAG_SERVICE_URL,
            auth_mode=settings.RAG_AUTH_MODE,
            timeout=settings.RAG_TIMEOUT,
        )
    if settings.APP_RUNTIME_ROLE != "gateway" or not settings.RAG_SERVICE_URL:
        return None
    return _rag_client_instance


async def close_rag_client() -> None:
    """Close the singleton RagClient.  Call during FastAPI shutdown."""
    global _rag_client_instance
    if _rag_client_instance is not None:
        await _rag_client_instance.close()
        _rag_client_instance = None


def _extract_user_jwt(request: Request) -> str | None:
    """Extract the user JWT from the incoming Gateway request's Authorization header.

    This JWT is forwarded to the external RAG service so that its
    ``get_current_user`` dependency can validate the user identity
    within the RAG container.
    """
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        return auth_header[len("Bearer "):]
    return None


async def _call_rag_status(
    db: AsyncSession,
    rag_client: RagClient | None,
    user_jwt: str | None = None,
) -> RagStatusResponse:
    """Call RAG status via external client or in-process path."""
    if rag_client is not None:
        try:
            result = await rag_client.status(user_jwt=user_jwt)
        except RagClientError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"RAG service unavailable: {exc.detail}",
            ) from exc
        return RagStatusResponse(
            source_count=result.get("source_count", 0),
            chunk_count=result.get("chunk_count", 0),
            embedded_chunk_count=result.get("embedded_chunk_count", 0),
            embedding_models=result.get("embedding_models", {}),
            vector_ready=result.get("embedded_chunk_count", 0) > 0,
        )
    status_result = await RagService(db).status()
    return RagStatusResponse(
        source_count=status_result.source_count,
        chunk_count=status_result.chunk_count,
        embedded_chunk_count=status_result.embedded_chunk_count,
        embedding_models=status_result.embedding_models,
        vector_ready=status_result.embedded_chunk_count > 0,
    )


async def _call_rag_search(
    db: AsyncSession,
    rag_client: RagClient | None,
    payload: RagSearchRequest,
    current_user: User,
    user_jwt: str | None = None,
) -> RagSearchResponse:
    """Call RAG search via external client or in-process path."""
    if rag_client is not None:
        try:
            external_result = await rag_client.search(
                payload.query,
                top_k=payload.top_k,
                intent=payload.intent,
                source_type=payload.source_type,
                discipline=payload.discipline,
                embedding_mode=payload.embedding_mode,
                user_jwt=user_jwt,
            )
        except RagClientError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"RAG service unavailable: {exc.detail}",
            ) from exc
        external_hits = external_result.get("hits", [])
        return RagSearchResponse(
            query=external_result.get("query", payload.query),
            mode=external_result.get("mode", "external"),
            latency_ms=external_result.get("latency_ms", 0),
            hits=[
                RagSearchHit(
                    citation=_citation_from_hit(hit),
                    content=hit.get("content", ""),
                )
                for hit in external_hits
            ],
        )
    try:
        local_result = await RagService(db).search(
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
        query=local_result.query,
        mode=local_result.mode,
        latency_ms=local_result.latency_ms,
        hits=[
            RagSearchHit(
                citation=_citation_from_hit(hit),
                content=hit.content,
            )
            for hit in local_result.hits
        ],
    )


async def _call_rag_dry_run(
    db: AsyncSession,
    rag_client: RagClient | None,
    payload: RagIngestRequest,
    user_jwt: str | None = None,
) -> RagIngestResponse:
    """Call RAG dry-run via external client or in-process path."""
    if rag_client is not None:
        try:
            external_result = await rag_client.run_dry_run(
                knowledge_root=payload.knowledge_root,
                user_jwt=user_jwt,
            )
        except RagClientError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"RAG service unavailable: {exc.detail}",
            ) from exc
        return RagIngestResponse(
            source_count=external_result.get("source_count", 0),
            chunk_count=external_result.get("chunk_count", 0),
            embedded_chunk_count=external_result.get("embedded_chunk_count", 0),
            source_paths=external_result.get("source_paths", []),
        )
    local_result = RagService(db).dry_run(payload.knowledge_root)
    return RagIngestResponse(**local_result.__dict__)


async def _call_rag_ingest(
    db: AsyncSession,
    rag_client: RagClient | None,
    payload: RagIngestRequest,
    user_jwt: str | None = None,
) -> RagIngestResponse:
    """Call RAG ingest via external client or in-process path."""
    if rag_client is not None:
        try:
            external_result = await rag_client.run_ingest(
                knowledge_root=payload.knowledge_root,
                embedding_mode=payload.embedding_mode,
                user_jwt=user_jwt,
            )
        except RagClientError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"RAG service unavailable: {exc.detail}",
            ) from exc
        return RagIngestResponse(
            source_count=external_result.get("source_count", 0),
            chunk_count=external_result.get("chunk_count", 0),
            embedded_chunk_count=external_result.get("embedded_chunk_count", 0),
            source_paths=external_result.get("source_paths", []),
        )
    try:
        local_result = await RagService(db).ingest(
            knowledge_root=payload.knowledge_root,
            embedding_mode=payload.embedding_mode,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return RagIngestResponse(**local_result.__dict__)


async def _call_rag_golden_eval(
    db: AsyncSession,
    rag_client: RagClient | None,
    payload: RagGoldenEvalRequest,
    user_jwt: str | None = None,
) -> RagGoldenEvalResponse:
    """Call RAG golden eval via external client or in-process path."""
    if rag_client is not None:
        try:
            result = await rag_client.run_golden_eval(
                top_k=payload.top_k,
                max_cases=payload.max_cases,
                embedding_mode=payload.embedding_mode,
                user_jwt=user_jwt,
            )
        except RagClientError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"RAG service unavailable: {exc.detail}",
            ) from exc
        cases_raw = result.get("cases", [])
        return RagGoldenEvalResponse(
            case_count=result.get("case_count", 0),
            passed_count=result.get("passed_count", 0),
            failed_count=result.get("failed_count", 0),
            cases=[
                RagGoldenEvalCaseResponse(**case)
                for case in cases_raw
            ],
        )
    try:
        local_result = await RagService(db).run_golden_eval(
            top_k=payload.top_k,
            max_cases=payload.max_cases,
            embedding_mode=payload.embedding_mode,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return RagGoldenEvalResponse(
        case_count=local_result.case_count,
        passed_count=local_result.passed_count,
        failed_count=local_result.failed_count,
        cases=[RagGoldenEvalCaseResponse(**case.__dict__) for case in local_result.cases],
    )


@router.get("/status", response_model=RagStatusResponse)
async def get_rag_status(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RagStatusResponse:
    rag_client = _get_rag_client_singleton()
    user_jwt = _extract_user_jwt(request)
    return await _call_rag_status(db, rag_client, user_jwt=user_jwt)


@router.post("/ingest/dry-run", response_model=RagIngestResponse)
async def dry_run_rag_ingest(
    request: Request,
    payload: RagIngestRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer")),
) -> RagIngestResponse:
    rag_client = _get_rag_client_singleton()
    user_jwt = _extract_user_jwt(request)
    return await _call_rag_dry_run(db, rag_client, payload, user_jwt=user_jwt)


@router.post("/ingest", response_model=RagIngestResponse)
async def ingest_rag_knowledge(
    request: Request,
    payload: RagIngestRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer")),
) -> RagIngestResponse:
    rag_client = _get_rag_client_singleton()
    user_jwt = _extract_user_jwt(request)
    return await _call_rag_ingest(db, rag_client, payload, user_jwt=user_jwt)


@router.post("/search", response_model=RagSearchResponse)
async def search_rag_knowledge(
    request: Request,
    payload: RagSearchRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RagSearchResponse:
    rag_client = _get_rag_client_singleton()
    user_jwt = _extract_user_jwt(request)
    return await _call_rag_search(db, rag_client, payload, current_user, user_jwt=user_jwt)


@router.post("/eval/golden", response_model=RagGoldenEvalResponse)
async def run_rag_golden_eval(
    request: Request,
    payload: RagGoldenEvalRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("Project Owner", "Design Engineer")),
) -> RagGoldenEvalResponse:
    rag_client = _get_rag_client_singleton()
    user_jwt = _extract_user_jwt(request)
    return await _call_rag_golden_eval(db, rag_client, payload, user_jwt=user_jwt)


def _citation_from_hit(hit: Any) -> RagCitation:
    # If hit is a dict with nested "citation", extract from sub-object
    # Guard against null / non-dict citation from external RAG
    if isinstance(hit, dict):
        raw_citation = hit.get("citation", hit)
        citation_data = raw_citation if isinstance(raw_citation, dict) else hit
        return RagCitation(
            chunk_id=citation_data.get("chunk_id", ""),
            chunk_key=citation_data.get("chunk_key", ""),
            source_key=citation_data.get("source_key", ""),
            source_path=citation_data.get("source_path", ""),
            title=citation_data.get("title", ""),
            source_type=citation_data.get("source_type", ""),
            discipline=citation_data.get("discipline"),
            score=citation_data.get("score", 0.0),
            metadata=citation_data.get("metadata", {}),
        )
    # Object path (in-process RagChunkHit with attributes)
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
