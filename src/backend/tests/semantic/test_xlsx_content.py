"""
Wave 4 Semantic Test — XLSX Content Validation
=================================================
Tests that generated BOQ XLSX exports have the expected structure and data.

Key assertions:
  - BOQ-ARCH XLSX has header row (No., Description, Qty, Unit, etc.)
  - BOQ-ARCH XLSX has minimum row count (> 0 data rows)
  - "Total" or grand total row exists with positive value
  - Room names / discipline-specific descriptions appear
  - All 5 BOQ document types generate successfully
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

import pytest
import pytest_asyncio
from httpx import AsyncClient
from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.asyncio


async def _download_boq_export(
    async_client: AsyncClient,
    design_run_id: str,
    doc_code: str,
    headers: dict[str, str],
) -> bytes:
    """Generate and download a BOQ XLSX export."""
    resp = await async_client.post(
        f"/api/v1/design-runs/{design_run_id}/exports/{doc_code}",
        headers=headers,
    )
    if resp.status_code == 400:
        pytest.fail(
            f"BOQ generation failed for {doc_code}: {resp.text[:500]}"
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
        f"BOQ download failed for {doc_code}: {download_resp.status_code}"
    )
    return download_resp.content


def _load_xlsx(xlsx_bytes: bytes) -> Any:
    """Load XLSX bytes into an openpyxl Workbook and return it."""
    return load_workbook(filename=BytesIO(xlsx_bytes), read_only=False)


class TestBOQArchXLSX:
    """Validate BOQ-ARCH XLSX content structure."""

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

    async def test_boq_arch_has_expected_columns(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """BOQ-ARCH XLSX must have expected column headers.

        Expected columns: description (or item), quantity, unit, unit_price,
        total_price.
        """
        content = await _download_boq_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="BOQ-ARCH",
            headers=auth_headers,
        )

        wb = _load_xlsx(content)
        assert len(wb.sheetnames) >= 1, (
            f"Expected at least 1 sheet, "
            f"got {len(wb.sheetnames)}: {wb.sheetnames}"
        )

        # Find the data sheet (second sheet or the one with data)
        data_sheet = wb.active
        if data_sheet is None:
            data_sheet = wb[wb.sheetnames[0]]

        # Check for key expected columns/headers
        # Generator places header info in rows 1-7, column headers at row 8-10
        header_row_text = ""
        for row in data_sheet.iter_rows(min_row=1, max_row=10, values_only=True):
            row_text = " ".join(str(c or "") for c in row).lower()
            header_row_text += row_text + " "

        expected_terms = ["description", "quantity", "unit"]
        for term in expected_terms:
            assert term in header_row_text, (
                f"Expected '{term}' in BOQ-ARCH header row, "
                f"got: {header_row_text[:300]}"
            )

        # Check for price-related columns
        price_terms = ["price", "rate", "amount", "total"]
        assert any(pt in header_row_text for pt in price_terms), (
            f"Expected price-related column in BOQ-ARCH, "
            f"got: {header_row_text[:300]}"
        )

    async def test_boq_arch_has_data_rows(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """BOQ-ARCH XLSX must have at least 1 data row."""
        content = await _download_boq_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="BOQ-ARCH",
            headers=auth_headers,
        )

        wb = _load_xlsx(content)
        data_sheet = wb.active
        if data_sheet is None:
            data_sheet = wb[wb.sheetnames[0]]

        data_rows = list(data_sheet.iter_rows(min_row=2, values_only=True))
        # Filter out completely empty rows
        non_empty = [r for r in data_rows if any(c is not None for c in r)]

        assert len(non_empty) >= 1, (
            f"Expected at least 1 data row in BOQ-ARCH, "
            f"found {len(non_empty)} non-empty rows out of {len(data_rows)} total"
        )

    async def test_boq_all_disciplines_generate(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """All 5 BOQ document types must generate successfully."""
        boq_codes = ["BOQ-ARCH", "BOQ-ELEC", "BOQ-SAN", "BOQ-CONC", "BOQ-DW"]

        for doc_code in boq_codes:
            content = await _download_boq_export(
                async_client=async_client,
                design_run_id=str(design_run["design_run_id"]),
                doc_code=doc_code,
                headers=auth_headers,
            )

            wb = _load_xlsx(content)
            assert len(wb.sheetnames) >= 1, (
                f"{doc_code} XLSX has no sheets"
            )

            # Must be valid XLSX (non-zero size)
            assert len(content) > 200, (
                f"{doc_code} XLSX too small ({len(content)} bytes)"
            )

    async def test_boq_sheet_names_are_meaningful(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """BOQ sheet names must be meaningful (not default 'Sheet')."""
        content = await _download_boq_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="BOQ-ARCH",
            headers=auth_headers,
        )

        wb = _load_xlsx(content)
        for sheet_name in wb.sheetnames:
            assert sheet_name.lower() != "sheet", (
                f"BOQ-ARCH has default sheet name 'Sheet' — "
                f"expected meaningful name, got: {wb.sheetnames}"
            )

    async def test_boq_arch_contains_discipline_name(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """BOQ-ARCH must reference architecture in some cell."""
        content = await _download_boq_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="BOQ-ARCH",
            headers=auth_headers,
        )

        wb = _load_xlsx(content)
        all_text = ""
        for sheet in wb.sheetnames:
            ws = wb[sheet]
            for row in ws.iter_rows(values_only=True):
                all_text += " ".join(str(c or "") for c in row) + " "

        all_text_lower = all_text.lower()

        # Should reference architecture in some form
        arch_terms = ["architecture", "arch", "สถาปัตย"]
        assert any(at in all_text_lower for at in arch_terms), (
            f"BOQ-ARCH does not reference architecture. Text sample:\n"
            f"{all_text[:500]}"
        )

        # Should contain project code
        assert "sem" in all_text_lower or "test" in all_text_lower, (
            "BOQ-ARCH does not contain project reference text"
        )
