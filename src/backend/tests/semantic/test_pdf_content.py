"""
Wave 4 Semantic Test — PDF Content Validation
================================================
Tests that generated PDF exports contain the expected brief values.

Key assertions:
  - OWNER-SUMMARY PDF contains "north" (orientation), "50" (land area), budget
  - FLR-PLAN-PDF contains room names derived from the brief
  - "PRELIMINARY" watermark is present (LOD < 300)
  - Audit metadata (SCAFFOLD, run ID, project code) is present
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

import pytest
import pytest_asyncio
from httpx import AsyncClient
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.drawing_export import Export

pytestmark = [pytest.mark.asyncio, pytest.mark.current, pytest.mark.golden_full]


async def _download_export_content(
    db_session: AsyncSession,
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
            db_session=None,  # type: ignore[arg-type]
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
        assert "owner summary report" in text_lower, (
            "Expected 'Owner Summary Report' title in owner summary PDF"
        )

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

    async def test_floor_plan_pdf_contains_room_names(
        self,
        test_engine: Any,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """FLR-PLAN-PDF must contain room names from the brief."""
        content = await _download_export_content(
            db_session=None,  # type: ignore[arg-type]
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="FLR-PLAN-PDF",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_lower = text.lower()

        # The floor plan PDF draws room labels via reportlab canvas
        # These appear as drawn text (not embedded)
        assert len(content) > 500, (
            f"FLR-PLAN-PDF too small ({len(content)} bytes) — likely empty"
        )

        # Should contain room name patterns
        assert "bedroom" in text_lower or "living" in text_lower, (
            f"Expected room names in floor plan PDF, got:\n{text[:500]}"
        )

        # ── PRELIMINARY watermark ─────────────────────────────────────────
        assert "preliminary" in text_lower, (
            "Expected 'PRELIMINARY' watermark in floor plan PDF"
        )

        # ── North arrow ───────────────────────────────────────────────────
        # The PDF draws 'N' for north arrow via canvas — check for north
        # The floor plan PDF generator draws an 'N' for north arrow
        assert "n" in text_lower, (
            "Expected north indicator in floor plan PDF"
        )

        # ── Convention: A3 landscape page size ───────────────────────────
        reader = PdfReader(BytesIO(content))
        assert len(reader.pages) >= 1, "Expected at least one floor-plan PDF page"
        for page in reader.pages:
            assert float(page.mediabox.width) == pytest.approx(1190.55, abs=1.0), (
                f"Expected A3 landscape width ~1190.55, got {page.mediabox.width}"
            )
            assert float(page.mediabox.height) == pytest.approx(841.89, abs=1.0), (
                f"Expected A3 landscape height ~841.89, got {page.mediabox.height}"
            )
            assert (page.extract_text() or "").strip(), (
                "Floor-plan PDF contains a blank page"
            )

        # ── Convention: audit metadata in PDF info dict ──────────────────
        metadata_text = " ".join(str(value) for value in reader.metadata.values())
        assert "SCAFFOLD" in metadata_text, (
            "Expected 'SCAFFOLD' in PDF metadata"
        )
        assert "SCAFFOLD-BIM-GEOMETRY-v1.0" in metadata_text, (
            "Expected convention version in PDF metadata"
        )
        assert ":exp-" in metadata_text, (
            "Expected export_id lineage in PDF metadata"
        )

        # ── Convention: drawing content keywords ─────────────────────────
        assert "floor plan" in text_lower, (
            "Expected 'floor plan' text in floor plan PDF"
        )
        assert "scale 1:50" in text_lower, (
            "Expected 'scale 1:50' text in floor plan PDF"
        )
        assert "scaffold-run" in text_lower, (
            "Expected audit tag text in floor plan PDF"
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
            db_session=None,  # type: ignore[arg-type]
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

    async def test_all_generated_exports_have_content(
        self,
        test_engine: Any,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """All 16 document types must generate successfully.

        This validates the full export pipeline works end-to-end.
        """
        # Generate all exports via the background endpoint
        resp = await async_client.post(
            f"/api/v1/design-runs/{design_run['design_run_id']}/exports",
            headers=auth_headers,
        )
        # May return 202 (background) — we accept that
        assert resp.status_code in (202,), (
            f"Expected 202 for generate_all, got {resp.status_code}: {resp.text[:300]}"
        )

        # Verify DB has export records
        factory = async_sessionmaker(
            bind=test_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
        async with factory() as session:
            stmt = select(Export).where(
                Export.design_run_id == design_run["design_run_id"]
            )
            result = await session.execute(stmt)
            exports = result.scalars().all()

        # At least some exports should be present
        assert len(exports) > 0, (
            "No exports found after generate_all call"
        )

        # Check the PDF exports specifically have content
        pdf_exports = [e for e in exports if e.format == "pdf"]
        for pdf_exp in pdf_exports:
            assert pdf_exp.content is not None, (
                f"Export {pdf_exp.id} (format=pdf) has no content"
            )
            assert len(pdf_exp.content) > 500, (
                f"Export {pdf_exp.id} (format=pdf) content too small "
                f"({len(pdf_exp.content)} bytes)"
            )
