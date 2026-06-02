"""
Wave 4 Semantic Test — Cross-Discipline PDF Content (X1 Project Summary, X2 Validation)
=========================================================================================
Tests that generated cross-discipline PDFs contain expected content:
  - X1 Project Summary: brief values, review status
  - X2 Validation Report: rule outcomes, standards cited

Key assertions:
  - X1 (OWNER-SUMMARY) parses as valid PDF with >= 1 page
  - X1 reflects brief: floors (2), bedrooms (3), lot area (50), orientation (north)
  - X1 contains budget indicator
  - X1 contains review status (PRELIMINARY/FOR REVIEW/ENGINEER/REVIEWED)
  - X2 Validation Report parses if generator exists
  - X2 contains >= 2 of PASS/FAIL/WARNING/INFO
  - X2 cites >= 1 of TIS/ACI/ASCE/IEC standards
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

import pytest
import pytest_asyncio
from httpx import AsyncClient
from pypdf import PdfReader
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.helpers.format_validators import validate_pdf_format
from tests.helpers.document_semantic_expectations import validate_document_semantics

pytestmark = [pytest.mark.asyncio, pytest.mark.current]

# Review status keywords (expect >= 1)
REVIEW_STATUS_KEYWORDS: list[str] = [
    "PRELIMINARY", "FOR REVIEW", "ENGINEER", "REVIEWED",
]

# Rule outcome keywords (expect >= 2)
RULE_OUTCOME_KEYWORDS: list[str] = ["PASS", "FAIL", "WARNING", "INFO"]

# Design standards cited (expect >= 1)
STANDARDS_KEYWORDS: list[str] = ["TIS", "ACI", "ASCE", "IEC"]


async def _download_export_content(
    async_client: AsyncClient,
    design_run_id: str,
    doc_code: str,
    headers: dict[str, str],
) -> bytes:
    """Generate and download an export, returning binary content."""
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


class TestX1ProjectSummaryPDF:
    """Validate X1 Project Summary PDF content."""

    @pytest_asyncio.fixture
    async def auth_headers(
        self, test_engine: AsyncEngine, test_user: dict[str, Any]
    ) -> dict[str, str]:
        from app.auth.jwt import create_access_token

        token = create_access_token(
            user_id=str(test_user["id"]),
            role_names=["Project Owner"],
        )
        return {"Authorization": f"Bearer {token}"}

    async def test_x1_parses(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """X1 (OWNER-SUMMARY) must parse as a valid PDF with >= 1 page."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="OWNER-SUMMARY",
            headers=auth_headers,
        )

        assert content[:5] == b"%PDF-", (
            f"X1 PDF does not start with PDF header: {content[:20]!r}"
        )
        reader = PdfReader(BytesIO(content))
        assert len(reader.pages) >= 1, (
            f"Expected >= 1 page in X1 PDF, got {len(reader.pages)}"
        )

    async def test_x1_reflects_brief(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """X1 PDF must reflect canonical brief values."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="OWNER-SUMMARY",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_lower = text.lower()

        # 2 floors
        assert "2" in text, (
            f"Expected '2' (floors) in X1 PDF, got:\n{text[:1000]}"
        )

        # 3 bedrooms
        assert "3" in text, (
            f"Expected '3' (bedrooms) in X1 PDF, got:\n{text[:1000]}"
        )

        # 50 sq.wah lot area
        assert "50" in text, (
            f"Expected '50' (lot area) in X1 PDF, got:\n{text[:1000]}"
        )

        # North orientation
        assert "north" in text_lower, (
            f"Expected 'north' orientation in X1 PDF, got:\n{text[:1000]}"
        )

        # Budget indicator
        assert "thb" in text_lower or "budget" in text_lower or "total" in text_lower, (
            f"Expected budget/cost indicator in X1 PDF, got:\n{text[:1000]}"
        )

    async def test_x1_has_review_status(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """X1 PDF must contain a review status indicator."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="OWNER-SUMMARY",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_upper = text.upper()

        found_status = [kw for kw in REVIEW_STATUS_KEYWORDS if kw in text_upper]
        assert len(found_status) >= 1, (
            f"Expected >= 1 of review status keywords "
            f"{REVIEW_STATUS_KEYWORDS} in X1 PDF, "
            f"found none in:\n{text[:1000]}"
        )


class TestX2ValidationReportPDF:
    """Validate X2 Validation Report PDF as a required current document."""

    @pytest_asyncio.fixture
    async def auth_headers(
        self, test_engine: AsyncEngine, test_user: dict[str, Any]
    ) -> dict[str, str]:
        from app.auth.jwt import create_access_token

        token = create_access_token(
            user_id=str(test_user["id"]),
            role_names=["Project Owner"],
        )
        return {"Authorization": f"Bearer {token}"}

    async def test_x2_validation_report_parses_with_semantic_contract(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """X2 must parse and satisfy validation-report semantic expectations."""
        resp = await async_client.post(
            f"/api/v1/design-runs/{design_run['design_run_id']}/exports/X2",
            headers=auth_headers,
        )

        if resp.status_code == 400:
            pytest.fail(
                "X2 Validation Report generator not yet implemented "
                "(justified gap — milestone M5, target 2026-11-01)"
            )

        assert resp.status_code in (200, 201), (
            f"Expected 200/201 for X2, got {resp.status_code}: {resp.text[:300]}"
        )

        body = resp.json()
        export_id = body["id"]

        download_resp = await async_client.get(
            f"/api/v1/exports/{export_id}/download",
            headers=auth_headers,
        )
        assert download_resp.status_code == 200, (
            f"X2 download failed: {download_resp.status_code}"
        )

        content = download_resp.content
        assert content[:5] == b"%PDF-", (
            f"X2 PDF does not start with PDF header: {content[:20]!r}"
        )
        validate_pdf_format(content, expected_paper_size="A3")
        validate_document_semantics(content, "X2")
        reader = PdfReader(BytesIO(content))
        assert len(reader.pages) >= 1, (
            f"Expected >= 1 page in X2 PDF, got {len(reader.pages)}"
        )

    async def test_x2_rule_outcomes(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """X2 PDF must contain rule outcome keywords."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="X2",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_upper = text.upper()

        found_outcomes = [
            kw for kw in RULE_OUTCOME_KEYWORDS if kw in text_upper
        ]
        assert len(found_outcomes) >= 3, (
            f"Expected >= 3 of rule outcome keywords "
            f"{RULE_OUTCOME_KEYWORDS} in X2 PDF, "
            f"found only {found_outcomes} in:\n{text[:1000]}"
        )
        for term in ["VALIDATION", "RULE", "SUMMARY", "DISCIPLINE"]:
            assert term in text_upper, (
                f"X2 missing validation report term {term!r}:\n{text[:1200]}"
            )

    async def test_x2_standards_cited(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """X2 PDF must cite at least one design standard."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="X2",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_upper = text.upper()

        found_standards = [
            kw for kw in STANDARDS_KEYWORDS if kw in text_upper
        ]
        assert len(found_standards) >= 2, (
            f"Expected >= 2 of standards keywords "
            f"{STANDARDS_KEYWORDS} in X2 PDF, "
            f"found {found_standards} in:\n{text[:1000]}"
        )
