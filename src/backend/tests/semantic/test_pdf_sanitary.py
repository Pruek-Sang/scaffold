"""
Wave 4 Semantic Test — Sanitary PDF Content (S1 Pipe Layout, S3 Pump & Tank)
============================================================================
Tests that generated sanitary PDFs contain expected content:
  - S1 Pipe Layout: water/drainage keywords, pipe diameter patterns
  - S3 Pump & Tank: calculation terms (PUMP, TANK, CAPACITY, etc.)

Key assertions:
  - S1 (PIPE-LAYOUT) parses if generator exists
  - S1 contains water/supply AND drain/waste keywords
  - S1 contains pipe diameter patterns (1/2", 3/4", etc.)
  - S3 (PUMP-CALC) parses if generator exists
  - S3 contains >= 3 calculation terms (PUMP/TANK/CAPACITY/DEMAND/WSFU/GPM/LPM)
"""

from __future__ import annotations

import re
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

# Pipe diameter patterns (Thai construction uses imperial pipe sizes)
PIPE_DIAMETER_PATTERN = re.compile(
    r"\d+\s*/\s*\d+\s*\"|"  # fractional inches: 1/2", 3/4"
    r"\d+\s*mm|"              # metric: 15mm, 20mm, 50mm
    r"\d+\.\d+\s*\"|"         # decimal inches: 0.5", 0.75"
    r"DN\d{2}"                # nominal diameter: DN15, DN20, DN50
)

# Calculation / engineering terms expected in pump & tank PDF
CALCULATION_TERMS: list[str] = [
    "PUMP", "TANK", "CAPACITY", "DEMAND", "WSFU", "GPM", "LPM",
]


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


class TestS1PipeLayoutPDF:
    """Validate S1 Pipe Layout PDF content."""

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

    async def test_s1_pipe_layout_pdf_has_required_systems(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """S1 must contain supply, drainage, vent, riser, slope, diameter, and units."""
        resp = await async_client.post(
            f"/api/v1/design-runs/{design_run['design_run_id']}/exports/PIPE-LAYOUT",
            headers=auth_headers,
        )

        if resp.status_code == 400:
            pytest.fail(
                "S1 Pipe Layout generator not yet implemented "
                "(justified gap — check DOCUMENT_GENERATORS)"
            )

        assert resp.status_code in (200, 201), (
            f"Expected 200/201 for PIPE-LAYOUT, got {resp.status_code}: {resp.text[:300]}"
        )

        body = resp.json()
        export_id = body["id"]

        download_resp = await async_client.get(
            f"/api/v1/exports/{export_id}/download",
            headers=auth_headers,
        )
        assert download_resp.status_code == 200, (
            f"S1 download failed: {download_resp.status_code}"
        )

        content = download_resp.content
        assert content[:5] == b"%PDF-", (
            f"S1 PDF does not start with PDF header: {content[:20]!r}"
        )
        validate_pdf_format(content, expected_paper_size="A3")
        validate_document_semantics(content, "PIPE-LAYOUT")
        reader = PdfReader(BytesIO(content))
        assert len(reader.pages) >= 1, (
            f"Expected >= 1 page in S1 PDF, got {len(reader.pages)}"
        )
        text = _extract_pdf_text(content)
        text_upper = text.upper()
        for term in ["SUPPLY", "DRAIN", "VENT", "RISER"]:
            assert term in text_upper, f"S1 missing required term {term!r}:\n{text[:1200]}"
        assert re.search(r"\b(?:DRAIN|SOIL)\s+DN[1-9]\d*\s+1:[1-9]\d*\s+\[[A-Z_]+\]", text_upper), (
            "S1 must print the actual slope ratio alongside a drainage route and diameter"
        )
        assert PIPE_DIAMETER_PATTERN.search(text), (
            f"S1 must include pipe diameter labels. Text:\n{text[:1200]}"
        )

    async def test_s1_water_and_drainage(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """S1 PDF must contain water/supply AND drain/waste keywords."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="PIPE-LAYOUT",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_lower = text.lower()

        # Water/supply keywords
        has_water = any(
            kw in text_lower for kw in ["water", "supply", "น้ำ"]
        )

        # Drain/waste keywords
        has_drain = any(
            kw in text_lower for kw in ["drain", "waste", "sewer", "ทิ้ง"]
        )

        assert has_water, (
            f"Expected water/supply keyword in S1 PDF, got:\n{text[:1000]}"
        )
        assert has_drain, (
            f"Expected drain/waste keyword in S1 PDF, got:\n{text[:1000]}"
        )

    async def test_s1_pipe_diameter(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """S1 PDF must contain pipe diameter patterns."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="PIPE-LAYOUT",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        matches = PIPE_DIAMETER_PATTERN.findall(text)

        assert len(matches) >= 1, (
            f"Expected pipe diameter pattern "
            f"({PIPE_DIAMETER_PATTERN.pattern}) in S1 PDF, "
            f"got:\n{text[:1000]}"
        )


class TestS3PumpTankPDF:
    """Validate S3 Pump & Tank Calculation PDF content."""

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

    async def test_s3_pump_calc_pdf_has_demand_tank_pump_sections(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """S3 must contain water demand, tank sizing, pump head/power, and units."""
        resp = await async_client.post(
            f"/api/v1/design-runs/{design_run['design_run_id']}/exports/PUMP-CALC",
            headers=auth_headers,
        )

        if resp.status_code == 400:
            pytest.fail(
                "S3 Pump Calc generator not yet implemented "
                "(justified gap — check DOCUMENT_GENERATORS)"
            )

        assert resp.status_code in (200, 201), (
            f"Expected 200/201 for PUMP-CALC, got {resp.status_code}: {resp.text[:300]}"
        )

        body = resp.json()
        export_id = body["id"]

        download_resp = await async_client.get(
            f"/api/v1/exports/{export_id}/download",
            headers=auth_headers,
        )
        assert download_resp.status_code == 200, (
            f"S3 download failed: {download_resp.status_code}"
        )

        content = download_resp.content
        assert content[:5] == b"%PDF-", (
            f"S3 PDF does not start with PDF header: {content[:20]!r}"
        )
        validate_pdf_format(content, expected_paper_size="A4")
        validate_document_semantics(content, "PUMP-CALC")
        reader = PdfReader(BytesIO(content))
        assert len(reader.pages) >= 1, (
            f"Expected >= 1 page in S3 PDF, got {len(reader.pages)}"
        )
        text = _extract_pdf_text(content)
        text_upper = text.upper()
        for term in ["DEMAND", "TANK", "PUMP", "HEAD", "POWER"]:
            assert term in text_upper, f"S3 missing required term {term!r}:\n{text[:1200]}"
        for unit in ["L/DAY", "L", "M", "W"]:
            assert unit in text_upper, f"S3 missing required unit {unit!r}:\n{text[:1200]}"

    async def test_s3_calculation_terms(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """S3 PDF must contain >= 3 pump/tank calculation terms."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="PUMP-CALC",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_upper = text.upper()

        found_terms = [t for t in CALCULATION_TERMS if t in text_upper]
        assert len(found_terms) >= 3, (
            f"Expected >= 3 of calculation terms {CALCULATION_TERMS} "
            f"in S3 PDF, found only {found_terms} in:\n{text[:1000]}"
        )
