"""Exercise project access, signoff and package downloads on a single local test design."""
from __future__ import annotations

import hashlib
import io
import json
import os
import uuid
import zipfile
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.models.admin import User
from app.models.audit import AuditEvent, LiabilityEvent
from app.models.bim_core import ProjectMember
from tests.conftest import auth_headers, create_test_user
from tests.integration.test_phase28h_design_run_roundtrip import (
    _create_brief_spec, _generate_export, _run_design, canonical_standard_profile as canonical_standard_profile,
)
from tests.integration.test_phase28i_site_validation import VALID_BRIEF


RUN_LIVE_WAVE23 = os.getenv("RUN_LIVE_WAVE23") == "1" and bool(os.getenv("DATABASE_URL"))

pytestmark = [
    pytest.mark.skipif(
        not RUN_LIVE_WAVE23,
        reason="Set RUN_LIVE_WAVE23=1 and DATABASE_URL to run the Wave 2/3 live guard.",
    ),
    pytest.mark.usefixtures("auto_apply_migrations", "canonical_standard_profile"),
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

def _session_factory(test_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


def _check_package(content: bytes, audience: str, run_id: str, codes: set[str]) -> None:
    with zipfile.ZipFile(io.BytesIO(content)) as bundle:
        assert bundle.testzip() is None and bundle.namelist()[0] == "cover.pdf"
        manifest = json.loads(bundle.read("manifest.json"))
        assert manifest["audience"] == audience and manifest["design_run_id"] == run_id
        assert {item["doc_code"] for item in manifest["documents"]} == codes
        for item in manifest["documents"]:
            assert item["design_run_id"] == run_id
            assert hashlib.sha256(bundle.read(item["filename"])).hexdigest() == item["sha256"]
        if audience == "engineer":
            assert manifest["cross_artifact_parity"]["verdict"] == "PASS"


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


async def _retire_test_users(test_engine: AsyncEngine, user_ids: list[uuid.UUID]) -> None:
    factory = _session_factory(test_engine)
    async with factory() as session:
        # Signed audit records retain the actor. A hard delete would rewrite the audit log.
        await session.execute(delete(ProjectMember).where(ProjectMember.user_id.in_(user_ids)))
        await session.execute(update(User).where(User.id.in_(user_ids)).values(is_active=False))
        await session.commit()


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
    project_factory: Any,
    test_engine: AsyncEngine,
) -> None:
    project = await project_factory(name="Wave 2/3 Live Guard", code=f"W23-{uuid.uuid4().hex[:6]}")
    project_id = project["id"]
    brief = await _create_brief_spec(async_client, auth_headers_fixture, project_id, content=VALID_BRIEF)
    run, _, _ = await _run_design(async_client, auth_headers_fixture, project_id, brief["spec_id"])
    run_id = run["id"]
    for code in ALL_GENERATED_EXPORT_CODES:
        await _generate_export(async_client, auth_headers_fixture, run_id, code)

    engineer_headers, engineer_user_id = await _create_role_headers(test_engine, "Engineer")
    contractor_headers, contractor_user_id = await _create_role_headers(test_engine, "Contractor")
    created_user_ids = [engineer_user_id, contractor_user_id]

    try:
        review_url = f"/api/v1/projects/{project_id}/engineer/review"
        outsider = await async_client.get(review_url, headers=engineer_headers)
        assert outsider.status_code in (403, 404)
        async with _session_factory(test_engine)() as session:
            for uid, role in ((engineer_user_id, "Engineer"), (contractor_user_id, "Contractor")):
                session.add(ProjectMember(project_id=uuid.UUID(project_id), user_id=uid, role=role))
            await session.commit()
        for headers in (auth_headers_fixture, contractor_headers):
            response = await async_client.get(review_url, headers=headers)
            assert response.status_code == 200 and not response.json()["engineer_only_props"]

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
        owner_codes = {"FLR-PLAN-PDF", "BOQ-ARCH", "BOQ-ELEC", "BOQ-SAN", "BOQ-CONC", "OWNER-SUMMARY", "BOQ-DW", "A2"}
        _check_package(owner_pack_response.content, "owner", run_id, owner_codes)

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
        props = review["engineer_only_props"]
        assert props and len({row["key"] for row in props}) == len(props)
        assert any(row.get("source") == "system_default" for row in props)
        _check_package(engineer_pack_response.content, "engineer", run_id, set(ALL_GENERATED_EXPORT_CODES))

        contractor_pack_response = await async_client.get(
            f"/api/v1/projects/{project['id']}/packages/contractor.zip",
            headers=contractor_headers,
        )
        assert contractor_pack_response.status_code == 200, contractor_pack_response.text
        contractor_codes = set(ALL_GENERATED_EXPORT_CODES) - {"OWNER-SUMMARY", "STR-CALC", "PUMP-CALC", "REBAR-SCHEDULE"}
        _check_package(contractor_pack_response.content, "contractor", run_id, contractor_codes)

        audit_count, liability_count = await _count_signoff_events(test_engine, project["id"])
        assert audit_count >= 4
        assert liability_count >= 4
    finally:
        await _retire_test_users(test_engine, created_user_ids)
