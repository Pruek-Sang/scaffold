"""
Wave 4 Semantic Test — Architecture PDF Content (A1 Floor Plans, A2 Elevations)
=================================================================================
Tests that generated A1 Floor Plan and A2 Elevation PDFs contain expected
brief-derived content: floor labels, orientation, lot area, audit tags.

Key assertions:
  - A1 (FLR-PLAN-PDF) parses as valid PDF with >= 1 page
  - A1 contains "Floor 1", "Floor 2" (2-floor scenario A)
  - A1 contains orientation (north-facing front)
  - A1 contains lot area (50 sq.wah)
  - A1 PDF metadata contains SCAFFOLD-RUN audit tag
  - A2 Elevations PDF parses if generator exists
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

import pytest
import pytest_asyncio
from httpx import AsyncClient
from pypdf import PdfReader
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.helpers.lineage import AUDIT_TAG_SEARCH_PATTERN
from tests.helpers.format_validators import validate_pdf_format
from tests.helpers.document_semantic_expectations import validate_document_semantics

pytestmark = [pytest.mark.asyncio, pytest.mark.current]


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


class TestA1FloorPlansPDF:
    """Validate A1 Floor Plans PDF content."""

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

    async def test_a1_parses_as_pdf(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """A1 (FLR-PLAN-PDF) must parse as a valid PDF with >= 1 page and correct formatting."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="FLR-PLAN-PDF",
            headers=auth_headers,
        )

        assert content[:5] == b"%PDF-", (
            f"A1 PDF does not start with PDF header: {content[:20]!r}"
        )
        reader = PdfReader(BytesIO(content))
        assert len(reader.pages) >= 1, (
            f"Expected >= 1 page in A1 PDF, got {len(reader.pages)} pages"
        )
        # Format-level validation: A3 paper size landscape/portrait and Sarabun font existence
        validate_pdf_format(content, expected_paper_size="A3", check_font="Sarabun")

    async def test_a1_contains_floor_labels(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """A1 PDF must contain floor labels for a 2-floor scenario (allowing ground floor)."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="FLR-PLAN-PDF",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_lower = text.lower()

        # Scenario A is a 2-floor building — expect "floor 1" / "ground floor" and "floor 2"
        assert "floor 1" in text_lower or "floor1" in text_lower or "ground floor" in text_lower, (
            f"Expected 'Floor 1' or 'Ground Floor' label in A1 PDF, got:\n{text[:1000]}"
        )
        assert "floor 2" in text_lower or "floor2" in text_lower, (
            f"Expected 'Floor 2' label in A1 PDF, got:\n{text[:1000]}"
        )

    async def test_a1_contains_orientation(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """A1 PDF must contain north orientation (scenario A faces north)."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="FLR-PLAN-PDF",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_lower = text.lower()

        assert "north" in text_lower or "n" in text_lower.split(), (
            f"Expected north orientation in A1 PDF, got:\n{text[:1000]}"
        )

    async def test_a1_contains_lot_area(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """A1 PDF must contain lot area (50 sq.wah from canonical brief)."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="FLR-PLAN-PDF",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)

        assert "50" in text, (
            f"Expected '50' (sq.wah lot area) in A1 PDF, got:\n{text[:1000]}"
        )

    async def test_a1_has_audit_tag(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """A1 PDF metadata must contain SCAFFOLD-RUN audit tag (unanchored check)."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="FLR-PLAN-PDF",
            headers=auth_headers,
        )

        reader = PdfReader(BytesIO(content))
        meta = reader.metadata or {}
        meta_text = " ".join(str(v) for v in meta.values())

        assert AUDIT_TAG_SEARCH_PATTERN.search(meta_text) is not None, (
            f"Expected SCAFFOLD-RUN audit tag in A1 PDF metadata, "
            f"got:\n{meta_text[:500]}"
        )


class TestA2ElevationsPDF:
    """Validate A2 Elevations PDF as a required current document."""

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

    async def test_a2_elevation_pdf_has_source_backed_content(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """A2 must contain elevation views, levels, openings, units, and audit metadata."""
        resp = await async_client.post(
            f"/api/v1/design-runs/{design_run['design_run_id']}/exports/A2",
            headers=auth_headers,
        )

        if resp.status_code == 400:
            pytest.fail(
                "A2 Elevations generator not yet implemented "
                "(justified gap — milestone M3, target 2026-09-15)"
            )

        assert resp.status_code in (200, 201), (
            f"Expected 200/201 for A2, got {resp.status_code}: {resp.text[:300]}"
        )

        body = resp.json()
        export_id = body["id"]

        download_resp = await async_client.get(
            f"/api/v1/exports/{export_id}/download",
            headers=auth_headers,
        )
        assert download_resp.status_code == 200, (
            f"A2 download failed: {download_resp.status_code}"
        )

        content = download_resp.content
        assert content[:5] == b"%PDF-", (
            f"A2 PDF does not start with PDF header: {content[:20]!r}"
        )
        validate_pdf_format(content, expected_paper_size="A3")
        validate_document_semantics(content, "A2")

        reader = PdfReader(BytesIO(content))
        assert len(reader.pages) >= 1, (
            f"Expected >= 1 page in A2 PDF, got {len(reader.pages)}"
        )
        text = _extract_pdf_text(content)
        text_upper = text.upper()
        assert "NO ELEVATION DATA AVAILABLE" not in text_upper, (
            f"A2 generated a no-data sheet instead of elevation proof:\n{text[:1000]}"
        )
        found_directions = [
            term for term in ["NORTH", "SOUTH", "EAST", "WEST", "ELEVATION"]
            if term in text_upper
        ]
        assert len(found_directions) >= 2, (
            "A2 must identify elevation directions/views. "
            f"Found {found_directions}; text:\n{text[:1200]}"
        )
        assert "FFL" in text_upper or "LEVEL" in text_upper, (
            f"A2 must include FFL/level markers. Text:\n{text[:1200]}"
        )
        assert any(term in text_upper for term in ["DOOR", "WINDOW", "OPENING", " D", " W"]), (
            f"A2 must show door/window/opening evidence. Text:\n{text[:1200]}"
        )
        assert "MM" in text_upper or " M" in text_upper or "SCALE" in text_upper, (
            f"A2 must include units or scale annotation. Text:\n{text[:1200]}"
        )
