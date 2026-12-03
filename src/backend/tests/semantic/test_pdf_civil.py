"""
Wave 4 Semantic Test — Civil PDF Content (C1 Structural Calc, C3 Load Combinations)
====================================================================================
Tests that generated civil/structural PDFs contain expected content:
  - C1 Structural Calculation: load types, concrete grade, seismic zone
  - C3 Load Combinations: combo formulas (1.4D, 1.2D+1.6L, etc.)

Key assertions:
  - C1 (STR-CALC) parses as valid PDF with >= 1 page
  - C1 contains >= 3 of DEAD LOAD/LIVE LOAD/WIND/SEISMIC/DL/LL
  - C1 contains concrete grade pattern (\\d{2,4}\\s*(KSC|MPA|N/MM)) or FC
  - C1 contains SEISMIC/ZONE/ASCE/TIS 1301/PGA keyword
  - C3 Load Combinations PDF parses with >= 3 combo formulas if generator exists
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

# Load type keywords (expect >= 3)
LOAD_TYPE_KEYWORDS: list[str] = [
    "DEAD LOAD", "LIVE LOAD", "WIND", "SEISMIC", "DL", "LL",
]

# Concrete grade pattern: 240 KSC, 30 MPA, 4000 PSI, FC'
CONCRETE_GRADE_PATTERN = re.compile(
    r"\b\d{2,4}\s*(KSC|MPA|N/MM|PSI)\b|"
    r"\bFC[" "\u2019" r"']\b|"
    r"\bFC\b",
    re.IGNORECASE,
)

# Seismic zone keywords
SEISMIC_KEYWORDS: list[str] = ["SEISMIC", "ZONE", "ASCE", "TIS 1301", "PGA"]

# Load combo pattern: 1.4D, 1.2D+1.6L, 0.9D+1.0W, etc.
LOAD_COMBO_PATTERN = re.compile(
    r"\d+\.?\d*\s*[DdLlWwEeSs]\s*\+?\s*"
    r"(\d+\.?\d*\s*[DdLlWwEeSs])?",
)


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


class TestC1StructuralCalcPDF:
    """Validate C1 Structural Calculation PDF content."""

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

    async def test_c1_parses(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """C1 (STR-CALC) must parse as a valid PDF with >= 1 page."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="STR-CALC",
            headers=auth_headers,
        )

        assert content[:5] == b"%PDF-", (
            f"C1 PDF does not start with PDF header: {content[:20]!r}"
        )
        reader = PdfReader(BytesIO(content))
        assert len(reader.pages) >= 1, (
            f"Expected >= 1 page in C1 PDF, got {len(reader.pages)}"
        )

    async def test_c1_load_types(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """C1 PDF must contain >= 3 load type keywords."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="STR-CALC",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_upper = text.upper()

        found_keywords = [
            kw for kw in LOAD_TYPE_KEYWORDS if kw in text_upper
        ]
        assert len(found_keywords) >= 3, (
            f"Expected >= 3 of load type keywords {LOAD_TYPE_KEYWORDS} "
            f"in C1 PDF, found only {found_keywords} in:\n{text[:1000]}"
        )

    async def test_c1_concrete_grade(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """C1 PDF must contain concrete grade information."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="STR-CALC",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        match = CONCRETE_GRADE_PATTERN.search(text)

        assert match is not None, (
            f"Expected concrete grade pattern "
            f"({CONCRETE_GRADE_PATTERN.pattern}) in C1 PDF, "
            f"got:\n{text[:1000]}"
        )

    async def test_c1_seismic_zone(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """C1 PDF must mention seismic zone or applicable standard."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="STR-CALC",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_upper = text.upper()

        found_seismic = [kw for kw in SEISMIC_KEYWORDS if kw in text_upper]
        assert len(found_seismic) >= 1, (
            f"Expected >= 1 of seismic keywords {SEISMIC_KEYWORDS} "
            f"in C1 PDF, found none in:\n{text[:1000]}"
        )


class TestC3LoadCombinationsPDF:
    """Validate C3 Load Combinations PDF as a required current document."""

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

    async def test_c3_load_combinations_pdf_has_u1_to_u6(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """C3 PDF must contain all required U1-U6 load combinations."""
        resp = await async_client.post(
            f"/api/v1/design-runs/{design_run['design_run_id']}/exports/C3",
            headers=auth_headers,
        )

        if resp.status_code == 400:
            pytest.fail(
                "C3 Load Combinations generator not yet implemented "
                "(justified gap — milestone M3.5, target 2026-09-30)"
            )

        assert resp.status_code in (200, 201), (
            f"Expected 200/201 for C3, got {resp.status_code}: {resp.text[:300]}"
        )

        body = resp.json()
        export_id = body["id"]

        download_resp = await async_client.get(
            f"/api/v1/exports/{export_id}/download",
            headers=auth_headers,
        )
        assert download_resp.status_code == 200, (
            f"C3 download failed: {download_resp.status_code}"
        )

        content = download_resp.content
        assert content[:5] == b"%PDF-", (
            f"C3 PDF does not start with PDF header: {content[:20]!r}"
        )
        validate_pdf_format(content, expected_paper_size="A4")
        validate_document_semantics(content, "C3")

        text = _extract_pdf_text(content)
        text_upper = text.upper()
        matches = LOAD_COMBO_PATTERN.findall(text)

        assert len(matches) >= 6, (
            f"Expected >= 6 load combination formulas in C3 PDF, "
            f"found {len(matches)}. Text:\n{text[:1000]}"
        )
        for combo_id in ["U1", "U2", "U3", "U4", "U5", "U6"]:
            assert combo_id in text_upper, (
                f"C3 missing required load combination {combo_id}. Text:\n{text[:1200]}"
            )
        for term in ["DEAD", "LIVE", "WIND", "SEISMIC", "กฎกระทรวง พ.ศ. 2566"]:
            assert term in text_upper, f"C3 missing required term {term!r}:\n{text[:1200]}"
        assert re.search(r"0\.9D\s*\+\s*1\.6W\s*\(UPLIFT\)", text_upper), "C3 Thai uplift combination missing"
