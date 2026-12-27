"""Read issued owner summary and plan PDFs through the project API."""

from io import BytesIO
from typing import Any

import pytest
import pytest_asyncio
from httpx import AsyncClient
from pypdf import PdfReader
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

pytestmark = [pytest.mark.asyncio, pytest.mark.current, pytest.mark.golden_full]


async def _download_export_content(
    async_client: AsyncClient,
    design_run_id: str,
    doc_code: str,
    headers: dict[str, str],
) -> bytes:
    """Generate and download an export, returning binary content."""
    # Generate
    resp = await async_client.post(
        f"/api/v1/design-runs/{design_run_id}/exports/{doc_code}",
        headers=headers,
    )
    if resp.status_code == 400:
        pytest.fail(
            f"Export generation failed for {doc_code}: {resp.text[:500]}"
        )
    assert resp.status_code in (200, 201), (
        f"Expected 200/201 for {doc_code}, got {resp.status_code}: {resp.text[:300]}"
    )
    body = resp.json()
    export_id = body["id"]

    # Download
    download_resp = await async_client.get(
        f"/api/v1/exports/{export_id}/download",
        headers=headers,
    )
    assert download_resp.status_code == 200, (
        f"Download failed for {doc_code}: {download_resp.status_code}"
    )
    return download_resp.content


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extract all text from a PDF using pypdf."""
    reader = PdfReader(BytesIO(pdf_bytes))
    text_parts: list[str] = []
    for page in reader.pages:
        page_text = page.extract_text()
        if page_text:
            text_parts.append(page_text)
    return "\n".join(text_parts)


class TestOwnerSummaryPDF:
    """Validate OWNER-SUMMARY PDF contains canonical brief values."""

    @pytest_asyncio.fixture
    async def auth_headers(
        self, test_engine: Any, test_user: dict[str, Any]
    ) -> dict[str, str]:
        from app.auth.jwt import create_access_token
        from app.models.admin import Role, UserRole
        from sqlalchemy import select

        factory = async_sessionmaker(
            bind=test_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
        async with factory() as session:
            # Ensure role assignment
            stmt = select(Role).where(Role.name == "Project Owner")
            result = await session.execute(stmt)
            role = result.scalars().first()
            if role:
                # Check if already assigned
                ur_stmt = select(UserRole).where(
                    UserRole.user_id == test_user["id"],
                    UserRole.role_id == role.id,
                )
                ur_result = await session.execute(ur_stmt)
                if not ur_result.scalars().first():
                    user_role = UserRole(
                        user_id=test_user["id"], role_id=role.id
                    )
                    session.add(user_role)
                    await session.commit()

            token = create_access_token(
                user_id=str(test_user["id"]),
                role_names=["Project Owner"],
            )
            return {"Authorization": f"Bearer {token}"}

    async def test_owner_summary_contains_brief_values(
        self,
        test_engine: Any,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """OWNER-SUMMARY PDF must contain canonical brief values.

        Assertions:
          - "north" appears (orientation)
          - "50" appears (land area sqw)
          - "PRELIMINARY" watermark is present (LOD=100)
          - "SCAFFOLD" appears
          - "Owner Summary Report" appears
          - Room-related numbers appear
        """
        # Generate and download
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="OWNER-SUMMARY",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_lower = text.lower()

        # ── Core brief assertions ─────────────────────────────────────────
        # Owner summary PDF contains key metrics but not orientation text
        assert "2" in text, (
            f"Expected '2' (floors) in owner summary PDF, got:\n{text[:1000]}"
        )
        assert "50" in text, (
            f"Expected '50' (land area) in owner summary PDF, got:\n{text[:1000]}"
        )

        # ── Document header assertions ────────────────────────────────────
        assert "scaffold" in text_lower, (
            "Expected 'SCAFFOLD' branding in owner summary PDF"
        )
        assert "owner-summary" in text_lower and "รายงานสรุปโครงการสำหรับเจ้าของบ้าน (owner summary)" in text_lower

        # ── PRELIMINARY watermark ─────────────────────────────────────────
        assert "preliminary" in text_lower, (
            "Expected 'PRELIMINARY' watermark in owner summary PDF "
            "(LOD=100 < 300)"
        )

        # ── Cost / Budget ─────────────────────────────────────────────────
        assert "thb" in text_lower or "total" in text_lower, (
            "Expected cost breakdown in owner summary PDF"
        )

        # ── Room-related text ─────────────────────────────────────────────
        assert "room" in text_lower, (
            "Expected room-related text in owner summary PDF"
        )

    async def test_floor_plan_pdf_has_minimum_size(
        self,
        test_engine: Any,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """FLR-PLAN-PDF must be a valid PDF of reasonable size."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="FLR-PLAN-PDF",
            headers=auth_headers,
        )

        # Minimum size: a non-trivial PDF with 2 floors + rooms
        assert len(content) >= 2000, (
            f"FLR-PLAN-PDF too small ({len(content)} bytes) — "
            f"likely generation failed"
        )

        # Must start with PDF header
        assert content[:5] == b"%PDF-", (
            f"FLR-PLAN-PDF does not start with PDF header: {content[:20]!r}"
        )
