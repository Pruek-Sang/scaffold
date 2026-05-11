"""FastAPI dependency for gating AI and brief request paths."""

from __future__ import annotations

import uuid
from typing import Any, cast

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.models.admin import User
from app.schemas.ai_governance import GovernanceDecisionRead
from app.services.ai_governance import AIGovernanceService


async def require_ai_governance(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GovernanceDecisionRead:
    """Consume AI quota before protected AI or brief endpoints execute."""

    project_id = _extract_project_id(request)
    path = request.url.path
    request_kind = "brief" if path.startswith("/api/v1/brief") else "ai"
    service = AIGovernanceService(db)
    decision = await service.evaluate_request(
        current_user,
        request_path=path,
        request_method=request.method,
        request_kind=request_kind,
        project_id=project_id,
        metadata={
            "query": dict(request.query_params),
            "client_host": request.client.host if request.client else None,
        },
    )
    body = GovernanceDecisionRead(
        decision=cast(Any, decision.decision),
        role_name=decision.role_name,
        quota_limit=decision.quota_limit,
        quota_used_before=decision.quota_used_before,
        quota_used_after=decision.quota_used_after,
        remaining_count=decision.remaining_count,
        status_code=decision.status_code,
        block_reason=decision.block_reason,
    )
    if not decision.allowed:
        raise HTTPException(
            status_code=decision.status_code,
            detail={
                "code": "E403AI001" if decision.status_code == 403 else "E429AI001",
                "message": decision.block_reason or "AI governance blocked request",
                "governance": body.model_dump(mode="json"),
            },
        )
    request.state.ai_governance = body
    return body


def _extract_project_id(request: Request) -> uuid.UUID | None:
    raw_project_id = request.path_params.get("project_id") or request.query_params.get("project_id")
    if raw_project_id is None:
        return None
    try:
        return uuid.UUID(str(raw_project_id))
    except ValueError:
        return None
