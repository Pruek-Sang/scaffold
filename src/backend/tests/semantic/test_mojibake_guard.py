"""
Wave 4 Semantic Test — Mojibake Detection Guard
=================================================
Ensures that generated document exports contain clean UTF-8 text without
mojibake (garbled characters from encoding mismatches).

Covers:
  - PDF exports: A1, X1, C1, E1
  - XLSX exports: A5 (BOQ-ARCH), E2 (LOAD-SCHEDULE)
  - DXF exports: FLR-PLAN-DXF

Key assertions:
  - No mojibake patterns in extracted PDF text
  - No mojibake patterns in XLSX cell text
  - DXF bytes decode cleanly as strict UTF-8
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

pytestmark = [pytest.mark.asyncio, pytest.mark.current]

# ── Mojibake detection constants ────────────────────────────────────────────

# Unicode replacement / placeholder characters indicating encoding corruption
MOJIBAKE_CHARS: set[str] = {"\ufffd", "\u25a1"}

# Common Thai mojibake byte sequences (from CP1252/ISO-8859-1 mis-decode of UTF-8)
# These patterns match "à¸" (0xC3 0xA0 0xC2 0xB8) and "à¹" (0xC3 0xA0 0xC2 0xB9)
# which are classic mojibake for Thai consonants "ท" and "ไ"
MOJIBAKE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"à¸"),
    re.compile(r"à¹"),
]


def _has_mojibake(text: str) -> tuple[bool, list[str]]:
    """Check a string for mojibake patterns.

    Returns:
        Tuple of (has_mojibake: bool, matched_patterns: list[str]).
    """
    matched: list[str] = []

    # Check for replacement characters
    for char in MOJIBAKE_CHARS:
        if char in text:
            matched.append(f"replacement_char: U+{ord(char):04X}")

    # Check for common mojibake byte sequences
    for pattern in MOJIBAKE_PATTERNS:
        if pattern.search(text):
            matched.append(f"pattern: {pattern.pattern!r}")

    return len(matched) > 0, matched


# ── PDF document codes to check for mojibake ────────────────────────────────
PDF_DOC_CODES: list[tuple[str, str]] = [
    ("A1", "FLR-PLAN-PDF"),
    ("X1", "OWNER-SUMMARY"),
    ("C1", "STR-CALC"),
    ("E1", "SLD"),
]

# ── XLSX document codes to check for mojibake ───────────────────────────────
XLSX_CODES: list[tuple[str, str]] = [
    ("A5", "BOQ-ARCH"),
    ("E2", "LOAD-SCHEDULE"),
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


def _extract_xlsx_text(xlsx_bytes: bytes) -> str:
    """Extract all cell text from an XLSX workbook."""
    from openpyxl import load_workbook

    wb = load_workbook(filename=BytesIO(xlsx_bytes), read_only=False)
    all_text_parts: list[str] = []
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        for row in ws.iter_rows(values_only=True):
            row_text = " ".join(str(c or "") for c in row)
            if row_text.strip():
                all_text_parts.append(row_text)
    return "\n".join(all_text_parts)


class TestPDFNoMojibake:
    """Verify PDF exports contain clean UTF-8 text without mojibake."""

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

    @pytest.mark.parametrize("doc_label,doc_code", PDF_DOC_CODES)
    async def test_pdf_no_mojibake(
        self,
        doc_label: str,
        doc_code: str,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Extracted PDF text for {doc_label} must have no mojibake."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code=doc_code,
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        has_moji, matched = _has_mojibake(text)

        assert not has_moji, (
            f"Mojibake detected in {doc_label} ({doc_code}) PDF text:\n"
            + "\n".join(matched)
            + f"\n\nText sample around issue:\n{text[:2000]}"
        )


class TestXLSXNoMojibake:
    """Verify XLSX exports contain clean UTF-8 text without mojibake."""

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

    @pytest.mark.parametrize("doc_label,doc_code", XLSX_CODES)
    async def test_xlsx_no_mojibake(
        self,
        doc_label: str,
        doc_code: str,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Extracted XLSX cell text for {doc_label} must have no mojibake."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code=doc_code,
            headers=auth_headers,
        )

        text = _extract_xlsx_text(content)
        has_moji, matched = _has_mojibake(text)

        assert not has_moji, (
            f"Mojibake detected in {doc_label} ({doc_code}) XLSX text:\n"
            + "\n".join(matched)
            + f"\n\nText sample around issue:\n{text[:2000]}"
        )


class TestDXFValidUTF8:
    """Verify DXF exports decode cleanly as strict UTF-8."""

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

    async def test_dxf_valid_utf8(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """FLR-PLAN-DXF bytes must decode as strict UTF-8.

        For multi-floor Mode 1 output (ZIP), each contained DXF must be valid UTF-8.
        For single-floor legacy output (raw DXF), the bytes themselves must be valid UTF-8.
        """
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="FLR-PLAN-DXF",
            headers=auth_headers,
        )

        import zipfile
        from io import BytesIO

        # If content is a ZIP (Mode 1 multi-floor), unwrap and check each DXF
        if content[:4] == b"PK\x03\x04":
            with zipfile.ZipFile(BytesIO(content)) as zf:
                dxf_names = [n for n in zf.namelist() if n.endswith(".dxf")]
                assert dxf_names, "ZIP contains no DXF files"
                for dxf_name in dxf_names:
                    dxf_bytes = zf.read(dxf_name)
                    try:
                        dxf_bytes.decode("utf-8", errors="strict")
                    except UnicodeDecodeError as exc:
                        pytest.fail(
                            f"{dxf_name} in ZIP contains non-UTF-8 bytes: {exc}"
                        )
                    text = dxf_bytes.decode("utf-8", errors="replace")
                    has_moji, matched = _has_mojibake(text)
                    assert not has_moji, (
                        f"Mojibake in {dxf_name}:\n"
                        + "\n".join(matched)
                        + f"\n\nSample:\n{text[:2000]}"
                    )
        else:
            # Legacy single-floor DXF
            try:
                content.decode("utf-8", errors="strict")
            except UnicodeDecodeError as exc:
                pytest.fail(
                    f"FLR-PLAN-DXF contains non-UTF-8 bytes: {exc}"
                )

            # Also check for mojibake in the decoded text
            text = content.decode("utf-8", errors="replace")
            has_moji, matched = _has_mojibake(text)

            assert not has_moji, (
                "Mojibake detected in FLR-PLAN-DXF:\n"
                + "\n".join(matched)
                + f"\n\nSample:\n{text[:2000]}"
            )
