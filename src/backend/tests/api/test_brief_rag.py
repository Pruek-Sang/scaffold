from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.models.bim_core import Project

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.usefixtures("auto_apply_migrations"),
]


async def test_brief_turn_returns_mapping_and_rag_citations(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    project_factory: Any,
    test_engine: AsyncEngine,
    auto_apply_migrations: None,
) -> None:
    ingest = await async_client.post(
        "/api/v1/rag/ingest",
        json={"embedding_mode": "none"},
        headers=auth_headers_fixture,
    )
    assert ingest.status_code == 200, ingest.text[:500]

    project = await project_factory(name="Brief RAG Test")
    try:
        response = await async_client.post(
            f"/api/v1/brief/projects/{project['id']}/turns",
            json={
                "input": {
                    "type": "text",
                    "content": (
                        "บ้าน 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ ที่ดิน 50 ตร.ว. "
                        "หันหน้าทิศเหนือ งบ 2.5 ล้าน อยู่ 4 คน จอดรถ 1 คัน "
                        "อยากได้โมเดิร์นไทยโปร่ง ๆ มีผู้สูงอายุ"
                    ),
                }
            },
            headers=auth_headers_fixture,
        )

        assert response.status_code == 201, response.text[:500]
        body = response.json()
        assert body["mode"] == "brief"
        assert body["mapping"]["program"]["floor_count"] == 2
        assert body["mapping"]["program"]["budget_million_thb"] == 2.5
        assert body["mapping"]["catalog"]["style_profile"] == "tropical_modern_thai"
        assert "plot_width" in body["unresolved"]
        assert body["citations"]
    finally:
        factory = async_sessionmaker(
            bind=test_engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
        async with factory() as session:
            await session.execute(delete(Project).where(Project.id == project["id"]))
            await session.commit()
