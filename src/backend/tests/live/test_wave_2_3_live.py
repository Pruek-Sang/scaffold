"""CONTRACT-ONLY: verifies API routing, signoff, and package mechanics. Does NOT validate artifact content quality."""
from __future__ import annotations

import io
import os
import uuid
import zipfile
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.models.admin import User
from app.models.audit import AuditEvent, LiabilityEvent
from app.models.catalog import StandardProfile
from app.models.drawing_export import Export
from app.models.run_results import DesignRun
from tests.conftest import auth_headers, create_test_user


RUN_LIVE_WAVE23 = os.getenv("RUN_LIVE_WAVE23") == "1" and bool(os.getenv("DATABASE_URL"))

pytestmark = [
    pytest.mark.skipif(
        not RUN_LIVE_WAVE23,
        reason="Set RUN_LIVE_WAVE23=1 and DATABASE_URL to run the Wave 2/3 live guard.",
    ),
    pytest.mark.usefixtures("auto_apply_migrations"),
    pytest.mark.asyncio,
]


ALL_GENERATED_EXPORT_CODES: tuple[str, ...] = (
    "BOQ-ARCH",
    "BOQ-ELEC",
    "BOQ-SAN",
    "BOQ-CONC",
    "BOQ-DW",
    "LOAD-SCHEDULE",
    "FIXTURE-SCHEDULE",
    "REBAR-SCHEDULE",
    "OWNER-SUMMARY",
    "STR-CALC",
    "PUMP-CALC",
    "SLD",
    "FLR-PLAN-PDF",
    "FLR-PLAN-DXF",
    "PIPE-LAYOUT",
    "AUTOLISP",
    "A2",
    "E3",
    "E4",
)

PDF_EXPORT_CODES = {
    "BOQ-ARCH",
    "BOQ-ELEC",
    "BOQ-SAN",
    "BOQ-CONC",
    "BOQ-DW",
    "LOAD-SCHEDULE",
    "FIXTURE-SCHEDULE",
    "REBAR-SCHEDULE",
    "OWNER-SUMMARY",
    "STR-CALC",
    "PUMP-CALC",
    "SLD",
    "FLR-PLAN-PDF",
}


def _session_factory(test_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


def _export_format(document_code: str) -> str:
    if document_code == "FLR-PLAN-DXF":
        return "dxf"
    if document_code == "AUTOLISP":
        return "lsp"
    if document_code == "PIPE-LAYOUT":
        return "svg"
    return "pdf" if document_code in PDF_EXPORT_CODES else "json"


def _zip_names(content: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(content), mode="r") as bundle:
        return bundle.namelist()


async def _create_role_headers(
    test_engine: AsyncEngine,
    role_name: str,
) -> tuple[dict[str, str], uuid.UUID]:
    factory = _session_factory(test_engine)
    async with factory() as session:
        user = await create_test_user(
            session,
            email=f"wave23-{role_name.lower()}-{uuid.uuid4().hex[:8]}@scaffold-live.dev",
            password="LiveTest123!",
            role_name=role_name,
        )
        headers = await auth_headers(session, user["id"])
        return headers, user["id"]


async def _delete_users(test_engine: AsyncEngine, user_ids: list[uuid.UUID]) -> None:
    factory = _session_factory(test_engine)
    async with factory() as session:
        await session.execute(delete(User).where(User.id.in_(user_ids)))
        await session.commit()


async def _seed_design_run_with_exports(
    test_engine: AsyncEngine,
    *,
    project_id: str,
    spec_id: str,
    actor_id: str,
) -> uuid.UUID:
    factory = _session_factory(test_engine)
    async with factory() as session:
        profile_result = await session.execute(
            select(StandardProfile).order_by(StandardProfile.created_at.desc()).limit(1)
        )
        standard_profile = profile_result.scalars().first()
        if standard_profile is None:
            standard_profile = StandardProfile(
                name=f"Wave 2/3 Live Profile {uuid.uuid4().hex[:8]}",
                version="1.0",
                rules_json={},
            )
            session.add(standard_profile)
            await session.flush()

        design_run = DesignRun(
            project_id=uuid.UUID(project_id),
            spec_id=uuid.UUID(spec_id),
            standard_profile_id=standard_profile.id,
            status="completed",
            input_snapshot={"source": "wave_2_3_live_guard"},
            result_summary={"ready_for_package_contract": True},
            created_by=uuid.UUID(actor_id),
        )
        session.add(design_run)
        await session.flush()

        for document_code in ALL_GENERATED_EXPORT_CODES:
            # NOTE: This seeds fake text content — this is a CONTRACT-ONLY test
            # that verifies API routing/signoff/package mechanics, NOT artifact quality.
            # Artifact quality is validated by semantic/ tests.
            content = f"SCAFFOLD live guard export: {document_code}\n".encode()
            export_format = _export_format(document_code)
            session.add(
                Export(
                    project_id=uuid.UUID(project_id),
                    design_run_id=design_run.id,
                    format=export_format,
                    file_path=f"exports/{design_run.id}/{document_code}.{export_format}",
                    file_size_bytes=len(content),
                    content=content,
                    export_metadata={
                        "document_code": document_code,
                        "document_name": document_code,
                        "source": "wave_2_3_live_guard",
                    },
                )
            )

        await session.commit()
        return design_run.id


async def _count_signoff_events(test_engine: AsyncEngine, project_id: str) -> tuple[int, int]:
    factory = _session_factory(test_engine)
    async with factory() as session:
        audit_count = await session.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(
                AuditEvent.action == "engineer_signoff_approved",
                AuditEvent.event_metadata["project_id"].as_string() == project_id,
            )
        )
        liability_count = await session.scalar(
            select(func.count())
            .select_from(LiabilityEvent)
            .where(
                LiabilityEvent.action == "engineer_signoff_approved",
                LiabilityEvent.event_metadata["project_id"].as_string() == project_id,
            )
        )
    return int(audit_count or 0), int(liability_count or 0)


async def test_wave_2_3_package_and_signoff_live_contract(
    async_client: AsyncClient,
    auth_headers_fixture: dict[str, str],
    auth_user: dict[str, Any],
    project_factory: Any,
    test_engine: AsyncEngine,
) -> None:
    project = await project_factory(name="Wave 2/3 Live Guard", code=f"W23-{uuid.uuid4().hex[:6]}")
    spec_response = await async_client.post(
        f"/api/v1/projects/{project['id']}/specs",
        headers=auth_headers_fixture,
        json={
            "source_type": "manual_live_guard",
            "spec_json": {
                "engineer_defaults": {
                    "floor_to_floor_m": 3.0,
                    "outside_wall_mm": 200,
                },
                "rooms": [
                    {
                        "floor": "ชั้น 1",
                        "name": "Living",
                        "room_id": "LIV-01",
                    }
                ],
            },
            "status": "draft",
        },
    )
    assert spec_response.status_code == 201, spec_response.text
    spec = spec_response.json()

    await _seed_design_run_with_exports(
        test_engine,
        project_id=project["id"],
        spec_id=spec["id"],
        actor_id=str(auth_user["id"]),
    )

    engineer_headers, engineer_user_id = await _create_role_headers(test_engine, "Engineer")
    contractor_headers, contractor_user_id = await _create_role_headers(test_engine, "Contractor")
    created_user_ids = [engineer_user_id, contractor_user_id]

    try:
        schedule_response = await async_client.get(
            f"/api/v1/projects/{project['id']}/schedule",
            headers=auth_headers_fixture,
        )
        assert schedule_response.status_code == 200, schedule_response.text
        schedule = schedule_response.json()
        assert schedule["project_id"] == project["id"]
        assert "rows" in schedule

        owner_pack_response = await async_client.get(
            f"/api/v1/projects/{project['id']}/packages/owner.zip",
            headers=auth_headers_fixture,
        )
        assert owner_pack_response.status_code == 200, owner_pack_response.text
        assert owner_pack_response.headers["content-type"] == "application/zip"
        assert "attachment;" in owner_pack_response.headers["content-disposition"]
        assert len(_zip_names(owner_pack_response.content)) == 6

        owner_engineer_pack_response = await async_client.get(
            f"/api/v1/projects/{project['id']}/packages/engineer.zip",
            headers=auth_headers_fixture,
        )
        assert owner_engineer_pack_response.status_code == 403

        contractor_locked_response = await async_client.get(
            f"/api/v1/projects/{project['id']}/packages/contractor.zip",
            headers=contractor_headers,
        )
        assert contractor_locked_response.status_code == 409

        owner_signoff_response = await async_client.post(
            f"/api/v1/projects/{project['id']}/engineer/signoff",
            headers=auth_headers_fixture,
            json={
                "comment": "owner cannot sign",
                "disciplines": ["architecture"],
                "license_number": "ENG-0000",
            },
        )
        assert owner_signoff_response.status_code == 403

        engineer_signoff_response = await async_client.post(
            f"/api/v1/projects/{project['id']}/engineer/signoff",
            headers=engineer_headers,
            json={
                "comment": "live guard approval",
                "disciplines": ["architecture", "electrical", "sanitary", "civil"],
                "license_number": "ENG-1234",
            },
        )
        assert engineer_signoff_response.status_code == 201, engineer_signoff_response.text
        assert len(engineer_signoff_response.json()["signed"]) == 4

        review_response = await async_client.get(
            f"/api/v1/projects/{project['id']}/engineer/review",
            headers=engineer_headers,
        )
        assert review_response.status_code == 200, review_response.text
        review = review_response.json()
        assert {row["status"] for row in review["discipline_status"]} == {"signed"}

        engineer_pack_response = await async_client.get(
            f"/api/v1/projects/{project['id']}/packages/engineer.zip",
            headers=engineer_headers,
        )
        assert engineer_pack_response.status_code == 200, engineer_pack_response.text
        assert len(_zip_names(engineer_pack_response.content)) == 19

        contractor_pack_response = await async_client.get(
            f"/api/v1/projects/{project['id']}/packages/contractor.zip",
            headers=contractor_headers,
        )
        assert contractor_pack_response.status_code == 200, contractor_pack_response.text
        assert len(_zip_names(contractor_pack_response.content)) == 10

        audit_count, liability_count = await _count_signoff_events(test_engine, project["id"])
        assert audit_count >= 4
        assert liability_count >= 4
    finally:
        await _delete_users(test_engine, created_user_ids)
