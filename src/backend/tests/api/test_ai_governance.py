"""AI governance quota, logging, and rollup tests."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, desc, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

NEON_URL = os.getenv("DATABASE_URL")
skip_no_db = pytest.mark.skipif(not NEON_URL, reason="No DATABASE_URL")

pytestmark = [
    pytest.mark.usefixtures("auto_apply_migrations"),
    pytest.mark.asyncio,
]


async def _create_user_with_role(
    db: AsyncSession,
    *,
    role_name: str,
) -> Any:
    from app.auth.password import hash_password
    from app.models.admin import Role, User, UserRole

    email = f"ai-governance-{role_name.lower().replace(' ', '-')}-{uuid.uuid4().hex[:8]}@scaffold-test.dev"
    user = User(
        email=email,
        password_hash=hash_password("AiGovernance123!"),
        display_name=f"AI Governance {role_name}",
        is_active=True,
        is_superuser=False,
    )
    db.add(user)
    await db.flush()

    role = (
        await db.execute(select(Role).where(Role.name == role_name))
    ).scalars().first()
    assert role is not None, f"Seed role missing: {role_name}"
    db.add(UserRole(user_id=user.id, role_id=role.id))
    await db.commit()
    await db.refresh(user)
    return user


@skip_no_db
async def test_ai_quota_endpoint_returns_owner_limit(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
) -> None:
    response = await async_client.get("/api/v1/ai/quota", headers=auth_headers_fixture)

    assert response.status_code == 200
    body = response.json()
    assert body["role_name"] == "Owner"
    assert body["quota_limit"] == 200
    assert body["remaining_count"] <= 200


@skip_no_db
async def test_owner_201st_ai_request_is_rate_limited(
    test_session: AsyncSession,
) -> None:
    from app.models.ai_governance import AiRequestLog
    from app.services.ai_governance import AIGovernanceService

    user = await _create_user_with_role(test_session, role_name="Project Owner")
    service = AIGovernanceService(test_session)

    for index in range(200):
        decision = await service.evaluate_request(
            user,
            request_path="/api/v1/brief/parse",
            request_method="POST",
            request_kind="brief",
            metadata={"test_index": index},
        )
        assert decision.allowed

    blocked = await service.evaluate_request(
        user,
        request_path="/api/v1/brief/parse",
        request_method="POST",
        request_kind="brief",
    )

    assert not blocked.allowed
    assert blocked.status_code == 429
    assert blocked.quota_used_before == 200

    log_count = (
        await test_session.execute(
            select(AiRequestLog).where(AiRequestLog.user_id == user.id)
        )
    ).scalars().all()
    assert len(log_count) == 201


@skip_no_db
async def test_contractor_ai_request_is_forbidden(
    test_session: AsyncSession,
) -> None:
    from app.models.ai_governance import AiRequestLog
    from app.services.ai_governance import AIGovernanceService

    user = await _create_user_with_role(test_session, role_name="Contractor")
    service = AIGovernanceService(test_session)

    decision = await service.evaluate_request(
        user,
        request_path="/api/v1/ai/generate",
        request_method="POST",
        request_kind="ai",
    )

    assert not decision.allowed
    assert decision.status_code == 403
    assert decision.quota_limit == 0

    log = (
        await test_session.execute(
            select(AiRequestLog).where(AiRequestLog.user_id == user.id)
        )
    ).scalars().first()
    assert log is not None
    assert log.decision == "blocked"


@skip_no_db
async def test_rollup_creates_ai_usage_row(
    test_session: AsyncSession,
) -> None:
    from app.models.ai_governance import AiTokenUsage
    from app.services.ai_governance import AIGovernanceService, rollup_ai_usage_for_date

    user = await _create_user_with_role(test_session, role_name="Engineer")
    service = AIGovernanceService(test_session)
    today = datetime.now(timezone.utc).date()

    await service.evaluate_request(
        user,
        request_path="/api/v1/ai/validate",
        request_method="POST",
        request_kind="ai",
        prompt_tokens=120,
        completion_tokens=32,
    )

    row_count = await rollup_ai_usage_for_date(test_session, usage_date=today)

    assert row_count >= 1
    usage = (
        await test_session.execute(
            select(AiTokenUsage).where(
                AiTokenUsage.usage_date == today,
                AiTokenUsage.user_id == user.id,
            )
        )
    ).scalars().first()
    assert usage is not None
    assert usage.request_count == 1
    assert usage.total_tokens == 152


@skip_no_db
async def test_ai_request_log_rejects_update_and_delete(
    test_session: AsyncSession,
) -> None:
    from app.models.ai_governance import AiRequestLog
    from app.services.ai_governance import AIGovernanceService

    user = await _create_user_with_role(test_session, role_name="Engineer")
    service = AIGovernanceService(test_session)
    await service.evaluate_request(
        user,
        request_path="/api/v1/ai/validate",
        request_method="POST",
        request_kind="ai",
    )

    log_id = (
        await test_session.execute(
            select(AiRequestLog.id)
            .where(AiRequestLog.user_id == user.id)
            .order_by(desc(AiRequestLog.occurred_at))
            .limit(1)
        )
    ).scalar_one()

    with pytest.raises(SQLAlchemyError):
        await test_session.execute(
            update(AiRequestLog)
            .where(AiRequestLog.id == log_id)
            .values(decision="blocked")
        )
        await test_session.commit()
    await test_session.rollback()

    with pytest.raises(SQLAlchemyError):
        await test_session.execute(delete(AiRequestLog).where(AiRequestLog.id == log_id))
        await test_session.commit()
    await test_session.rollback()
