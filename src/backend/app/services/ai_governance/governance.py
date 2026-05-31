"""Rule-based AI governance and quota decisions."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Sequence

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin import User
from app.models.ai_governance import AiRequestLog, EditQuotaState
from app.repositories.auth import UserRepository


AI_ROLE_QUOTAS: dict[str, int] = {
    "Project Owner": 200,
    "Owner": 200,
    "Engineer": 200,
    "Design Engineer": 200,
    "Contractor": 0,
}

ROLE_DISPLAY_NAME: dict[str, str] = {
    "Project Owner": "Owner",
    "Owner": "Owner",
    "Engineer": "Engineer",
    "Design Engineer": "Engineer",
    "Contractor": "Contractor",
}


@dataclass(frozen=True)
class AIGovernanceDecision:
    """Outcome of a deterministic governance decision."""

    decision: str
    role_name: str
    quota_limit: int
    quota_used_before: int
    quota_used_after: int
    remaining_count: int
    status_code: int
    block_reason: str | None = None

    @property
    def allowed(self) -> bool:
        return self.decision == "allowed"


class AIGovernanceService:
    """No-LLM governance gate for AI and brief-editing requests."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_quota_status(
        self,
        user: User,
        *,
        quota_date: date | None = None,
        project_id: uuid.UUID | None = None,
    ) -> tuple[AIGovernanceDecision, int]:
        """Return current quota state without consuming a request."""

        effective_date = quota_date or datetime.now(timezone.utc).date()
        role_name, quota_limit = await self._resolve_quota(user)
        state = await self._get_quota_state(
            user_id=user.id,
            quota_date=effective_date,
            role_name=role_name,
            quota_limit=quota_limit,
            project_id=None,
            create=False,
        )
        used = state.used_count if state else 0
        blocked = state.blocked_count if state else 0
        remaining = max(quota_limit - used, 0)
        decision = AIGovernanceDecision(
            decision="allowed" if remaining > 0 else "blocked",
            role_name=role_name,
            quota_limit=quota_limit,
            quota_used_before=used,
            quota_used_after=used,
            remaining_count=remaining,
            status_code=200 if quota_limit > 0 else 403,
            block_reason=None if quota_limit > 0 else "Role is not allowed to call AI",
        )
        return decision, blocked

    async def evaluate_request(
        self,
        user: User,
        *,
        request_path: str,
        request_method: str,
        request_kind: str,
        project_id: uuid.UUID | None = None,
        metadata: dict[str, Any] | None = None,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        latency_ms: int | None = None,
        quota_date: date | None = None,
    ) -> AIGovernanceDecision:
        """Consume one quota unit if the role and daily quota allow it.

        The method is deliberately deterministic and database-bound only.
        It does not call an LLM, vector store, or external provider.
        """

        effective_date = quota_date or datetime.now(timezone.utc).date()
        role_name, quota_limit = await self._resolve_quota(user)
        state = await self._get_quota_state(
            user_id=user.id,
            quota_date=effective_date,
            role_name=role_name,
            quota_limit=quota_limit,
            project_id=None,
            create=True,
        )
        if state is None:
            raise RuntimeError("Quota state was not created")

        used_before = state.used_count
        now = datetime.now(timezone.utc)

        if quota_limit <= 0:
            state.blocked_count += 1
            state.last_request_at = now
            state.updated_at = now
            decision = AIGovernanceDecision(
                decision="blocked",
                role_name=role_name,
                quota_limit=quota_limit,
                quota_used_before=used_before,
                quota_used_after=used_before,
                remaining_count=0,
                status_code=403,
                block_reason="Role is not allowed to call AI",
            )
        elif used_before >= quota_limit:
            state.blocked_count += 1
            state.last_request_at = now
            state.updated_at = now
            decision = AIGovernanceDecision(
                decision="blocked",
                role_name=role_name,
                quota_limit=quota_limit,
                quota_used_before=used_before,
                quota_used_after=used_before,
                remaining_count=0,
                status_code=429,
                block_reason="Daily AI quota exceeded",
            )
        else:
            state.used_count += 1
            state.last_request_at = now
            state.updated_at = now
            used_after = state.used_count
            decision = AIGovernanceDecision(
                decision="allowed",
                role_name=role_name,
                quota_limit=quota_limit,
                quota_used_before=used_before,
                quota_used_after=used_after,
                remaining_count=max(quota_limit - used_after, 0),
                status_code=200,
            )

        self.db.add(
            AiRequestLog(
                user_id=user.id,
                project_id=project_id,
                request_path=request_path,
                request_method=request_method.upper(),
                request_kind=request_kind,
                role_name=role_name,
                decision=decision.decision,
                block_reason=decision.block_reason,
                quota_limit=quota_limit,
                quota_used_before=used_before,
                quota_used_after=decision.quota_used_after,
                prompt_tokens=max(prompt_tokens, 0),
                completion_tokens=max(completion_tokens, 0),
                total_tokens=max(prompt_tokens, 0) + max(completion_tokens, 0),
                latency_ms=latency_ms,
                request_metadata=metadata or {},
                occurred_at=now,
            )
        )
        await self.db.commit()
        return decision

    async def get_daily_usage(
        self,
        user: User,
        *,
        usage_date: date,
    ) -> dict[str, int | str | uuid.UUID | date]:
        role_name, _quota_limit = await self._resolve_quota(user)
        start = datetime.combine(usage_date, time.min, tzinfo=timezone.utc)
        end = start + timedelta(days=1)
        stmt = select(
            func.count(AiRequestLog.id).label("request_count"),
            func.coalesce(
                func.sum(case((AiRequestLog.decision == "blocked", 1), else_=0)),
                0,
            ).label("blocked_count"),
            func.coalesce(func.sum(AiRequestLog.prompt_tokens), 0).label("prompt_tokens"),
            func.coalesce(func.sum(AiRequestLog.completion_tokens), 0).label("completion_tokens"),
            func.coalesce(func.sum(AiRequestLog.total_tokens), 0).label("total_tokens"),
        ).where(
            AiRequestLog.user_id == user.id,
            AiRequestLog.occurred_at >= start,
            AiRequestLog.occurred_at < end,
        )
        row = (await self.db.execute(stmt)).one()
        return {
            "usage_date": usage_date,
            "user_id": user.id,
            "role_name": role_name,
            "request_count": int(row.request_count or 0),
            "blocked_count": int(row.blocked_count or 0),
            "prompt_tokens": int(row.prompt_tokens or 0),
            "completion_tokens": int(row.completion_tokens or 0),
            "total_tokens": int(row.total_tokens or 0),
        }

    async def get_project_usage(
        self,
        user: User,
        *,
        project_id: uuid.UUID,
    ) -> dict[str, int | str | uuid.UUID]:
        role_name, _quota_limit = await self._resolve_quota(user)
        stmt = select(
            func.count(AiRequestLog.id).label("request_count"),
            func.coalesce(
                func.sum(case((AiRequestLog.decision == "blocked", 1), else_=0)),
                0,
            ).label("blocked_count"),
            func.coalesce(func.sum(AiRequestLog.prompt_tokens), 0).label("prompt_tokens"),
            func.coalesce(func.sum(AiRequestLog.completion_tokens), 0).label("completion_tokens"),
            func.coalesce(func.sum(AiRequestLog.total_tokens), 0).label("total_tokens"),
        ).where(
            AiRequestLog.user_id == user.id,
            AiRequestLog.project_id == project_id,
        )
        row = (await self.db.execute(stmt)).one()
        return {
            "project_id": project_id,
            "role_name": role_name,
            "request_count": int(row.request_count or 0),
            "blocked_count": int(row.blocked_count or 0),
            "prompt_tokens": int(row.prompt_tokens or 0),
            "completion_tokens": int(row.completion_tokens or 0),
            "total_tokens": int(row.total_tokens or 0),
        }

    async def _resolve_quota(self, user: User) -> tuple[str, int]:
        repo = UserRepository(self.db)
        user_with_roles = await repo.get_with_roles(user.id)
        role_names: list[str] = []
        if user_with_roles is not None:
            role_names = [
                user_role.role.name
                for user_role in user_with_roles.user_roles
                if user_role.role and user_role.role.name
            ]
        return resolve_role_quota(role_names)

    async def _get_quota_state(
        self,
        *,
        user_id: uuid.UUID,
        quota_date: date,
        role_name: str,
        quota_limit: int,
        project_id: uuid.UUID | None,
        create: bool,
    ) -> EditQuotaState | None:
        project_filter = (
            EditQuotaState.project_id.is_(None)
            if project_id is None
            else EditQuotaState.project_id == project_id
        )
        stmt = (
            select(EditQuotaState)
            .where(
                EditQuotaState.user_id == user_id,
                EditQuotaState.quota_date == quota_date,
                EditQuotaState.role_name == role_name,
                project_filter,
            )
            .limit(1)
        )
        result = await self.db.execute(stmt)
        state = result.scalars().first()

        if state is None and create:
            state = EditQuotaState(
                quota_date=quota_date,
                user_id=user_id,
                project_id=project_id,
                role_name=role_name,
                quota_limit=quota_limit,
                used_count=0,
                blocked_count=0,
            )
            self.db.add(state)
            await self.db.flush()
        elif state is not None and state.quota_limit != quota_limit:
            state.quota_limit = quota_limit
            state.updated_at = datetime.now(timezone.utc)
            await self.db.flush()

        return state


def resolve_role_quota(role_names: Sequence[str]) -> tuple[str, int]:
    """Map backend role names to Phase 15 AI quota tiers."""

    best_role = "Contractor"
    best_quota = 0
    for role_name in role_names:
        quota = AI_ROLE_QUOTAS.get(role_name, 0)
        if quota >= best_quota:
            best_role = ROLE_DISPLAY_NAME.get(role_name, role_name)
            best_quota = quota
    return best_role, best_quota
