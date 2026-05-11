"""AI governance read endpoints."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.core.database import get_db
from app.models.admin import User
from app.schemas.ai_governance import AiProjectUsageRead, AiQuotaRead, AiUsageRead
from app.services.ai_governance import AIGovernanceService

router = APIRouter(prefix="/ai", tags=["AI Governance"])


@router.get("/quota", response_model=AiQuotaRead)
async def get_ai_quota(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiQuotaRead:
    """Return current user's deterministic daily AI quota status."""

    service = AIGovernanceService(db)
    decision, blocked_count = await service.get_quota_status(current_user)
    quota_date = datetime.now(timezone.utc).date()
    reset_at = datetime.combine(quota_date + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return AiQuotaRead(
        quota_date=quota_date,
        reset_at=reset_at,
        role_name=decision.role_name,
        quota_limit=decision.quota_limit,
        used_count=decision.quota_used_before,
        remaining_count=decision.remaining_count,
        blocked_count=blocked_count,
    )


@router.get("/usage", response_model=AiUsageRead)
async def get_ai_usage(
    usage_date: date | None = Query(default=None, alias="date"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiUsageRead:
    """Return AI usage summary for the authenticated user and date."""

    effective_date = usage_date or datetime.now(timezone.utc).date()
    service = AIGovernanceService(db)
    usage: dict[str, Any] = await service.get_daily_usage(current_user, usage_date=effective_date)
    return AiUsageRead.model_validate(usage)


@router.get("/usage/project/{project_id}", response_model=AiProjectUsageRead)
async def get_ai_project_usage(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AiProjectUsageRead:
    """Return project-scoped AI usage summary for the authenticated user."""

    service = AIGovernanceService(db)
    usage: dict[str, Any] = await service.get_project_usage(current_user, project_id=project_id)
    return AiProjectUsageRead.model_validate(usage)
