"""Manual daily AI usage rollup service."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import case, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai_governance import AiRequestLog, AiTokenUsage


async def rollup_ai_usage_for_date(
    db: AsyncSession,
    *,
    usage_date: date,
) -> int:
    """Rebuild daily token usage rows from append-only request logs."""

    start = datetime.combine(usage_date, time.min, tzinfo=timezone.utc)
    end = start + timedelta(days=1)

    await db.execute(delete(AiTokenUsage).where(AiTokenUsage.usage_date == usage_date))

    stmt = (
        select(
            AiRequestLog.user_id,
            AiRequestLog.project_id,
            AiRequestLog.role_name,
            func.count(AiRequestLog.id).label("request_count"),
            func.coalesce(
                func.sum(case((AiRequestLog.decision == "blocked", 1), else_=0)),
                0,
            ).label("blocked_count"),
            func.coalesce(func.sum(AiRequestLog.prompt_tokens), 0).label("prompt_tokens"),
            func.coalesce(func.sum(AiRequestLog.completion_tokens), 0).label("completion_tokens"),
            func.coalesce(func.sum(AiRequestLog.total_tokens), 0).label("total_tokens"),
        )
        .where(AiRequestLog.occurred_at >= start, AiRequestLog.occurred_at < end)
        .group_by(
            AiRequestLog.user_id,
            AiRequestLog.project_id,
            AiRequestLog.role_name,
        )
    )
    rows = (await db.execute(stmt)).all()
    now = datetime.now(timezone.utc)

    for row in rows:
        db.add(
            AiTokenUsage(
                usage_date=usage_date,
                user_id=row.user_id,
                project_id=row.project_id,
                role_name=row.role_name,
                request_count=int(row.request_count or 0),
                blocked_count=int(row.blocked_count or 0),
                prompt_tokens=int(row.prompt_tokens or 0),
                completion_tokens=int(row.completion_tokens or 0),
                total_tokens=int(row.total_tokens or 0),
                created_at=now,
                updated_at=now,
            )
        )

    await db.commit()
    return len(rows)
