"""
Wave 4 Semantic Test — A5 Architecture BOQ XLSX Content Validation
====================================================================
Tests that the A5 (BOQ-ARCH) XLSX export has the expected structure,
including a data sheet with BOQ columns, minimum row count, non-zero
quantities, and audit tag metadata.

Key assertions:
  - openpyxl.load_workbook succeeds
  - Sheet name contains boq/bill/quantity/schedule
  - Header row has Description, Quantity, Unit, Price/Total (>= 4 of 5)
  - At least 10 data rows with >= 3 non-empty cells
  - Hidden/metadata sheet contains SCAFFOLD-RUN audit tag
  - Quantity column has all non-zero values (or explicit "no price" note)
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

import pytest
import pytest_asyncio
from httpx import AsyncClient
from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = [pytest.mark.asyncio, pytest.mark.current, pytest.mark.golden_full]

BOQ_CODE = "BOQ-ARCH"
REQUIRED_HEADER_TERMS = ["description", "quantity", "unit", "price", "total"]
MIN_REQUIRED_TERMS = 4
MIN_DATA_ROWS = 10
MIN_NON_EMPTY_CELLS = 3


async def _auth_headers(
    test_engine: AsyncEngine, test_user: dict[str, Any]
) -> dict[str, str]:
    from app.auth.jwt import create_access_token

    token = create_access_token(
        user_id=str(test_user["id"]),
        role_names=["Project Owner"],
    )
    return {"Authorization": f"Bearer {token}"}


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
        pytest.fail(f"BOQ generation failed for {doc_code}: {resp.text[:500]}")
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


def _collect_all_text(workbook: Any) -> str:
    """Concatenate all cell text from all sheets into one lowercase string."""
    all_text = ""
    for sheet_name in workbook.sheetnames:
        ws = workbook[sheet_name]
        for row in ws.iter_rows(values_only=True):
            all_text += " ".join(str(c or "") for c in row) + " "
    return all_text.lower()


# ── Test class ────────────────────────────────────────────────────────────────


class TestA5ArchitectureBOQ:
    """Validate A5 (BOQ-ARCH) XLSX content structure."""

    @pytest_asyncio.fixture
    async def auth_headers(
        self, test_engine: AsyncEngine, test_user: dict[str, Any]
    ) -> dict[str, str]:
        return await _auth_headers(test_engine, test_user)

    async def test_a5_parses(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """BOQ-ARCH XLSX must open successfully with openpyxl.load_workbook."""
        content = await _download_boq_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code=BOQ_CODE,
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        assert len(wb.sheetnames) >= 1, (
            f"Expected at least 1 sheet, got {len(wb.sheetnames)}: {wb.sheetnames}"
        )

    async def test_a5_has_boq_sheet(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """At least one sheet name must contain boq/bill/quantity/schedule."""
        content = await _download_boq_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code=BOQ_CODE,
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        boq_terms = ["boq", "bill", "quantity", "schedule"]
        matched = [
            s for s in wb.sheetnames
            if any(t in s.lower() for t in boq_terms)
        ]
        assert matched, (
            f"No sheet name contains any BOQ term {boq_terms}. "
            f"Sheet names: {wb.sheetnames}"
        )

    async def test_a5_required_columns(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Header row must contain >= 4 of: Description, Quantity, Unit, Price, Total."""
        content = await _download_boq_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code=BOQ_CODE,
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        data_sheet = wb.active
        if data_sheet is None:
            data_sheet = wb[wb.sheetnames[0]]

        # Scan first 15 rows for column headers
        all_text = ""
        for row in data_sheet.iter_rows(min_row=1, max_row=15, values_only=True):
            all_text += " ".join(str(c or "").lower() for c in row) + " "

        found_terms = [t for t in REQUIRED_HEADER_TERMS if t in all_text]
        assert len(found_terms) >= MIN_REQUIRED_TERMS, (
            f"Expected >= {MIN_REQUIRED_TERMS} of {REQUIRED_HEADER_TERMS} "
            f"in BOQ header row, found {len(found_terms)}: {found_terms}. "
            f"Header text: {all_text[:400]}"
        )

    async def test_a5_data_rows(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """BOQ-ARCH must have >= 10 data rows with >= 3 non-empty cells each."""
        content = await _download_boq_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code=BOQ_CODE,
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        data_sheet = wb.active
        if data_sheet is None:
            data_sheet = wb[wb.sheetnames[0]]

        # Collect data rows (skip header rows in first 10)
        data_rows = list(data_sheet.iter_rows(min_row=11, values_only=True))
        non_empty = [
            r for r in data_rows
            if sum(1 for c in r if c is not None and str(c).strip()) >= MIN_NON_EMPTY_CELLS
        ]
        assert len(non_empty) >= MIN_DATA_ROWS, (
            f"Expected at least {MIN_DATA_ROWS} data rows with >= {MIN_NON_EMPTY_CELLS} "
            f"non-empty cells, found {len(non_empty)} out of {len(data_rows)} scanned."
        )

    async def test_a5_metadata_sheet_has_audit_tag(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Some sheet/cell in the workbook must contain the SCAFFOLD-RUN audit tag."""
        content = await _download_boq_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code=BOQ_CODE,
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        all_text = _collect_all_text(wb)

        assert "scaffold-run" in all_text, (
            f"Expected 'SCAFFOLD-RUN' audit tag in BOQ workbook. "
            f"Text sample: {all_text[:500]}"
        )

    async def test_a5_quantities_non_zero(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Quantity column must have all non-zero values (or explicit 'no price' note).

        This test locates a column containing 'quantity' (or 'qty') in the
        header area (rows 1-15) and asserts all data values below it are > 0.
        """
        content = await _download_boq_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code=BOQ_CODE,
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        ws = wb.active

        # Locate the quantity column
        quantity_col_idx: int | None = None
        header_row_idx: int = 1
        for row_idx in range(1, 16):
            for col_idx in range(1, ws.max_column + 1):
                cell_val = str(ws.cell(row=row_idx, column=col_idx).value or "").lower()
                if "quantity" in cell_val or cell_val in ("qty", "ปริมาณ"):
                    quantity_col_idx = col_idx
                    header_row_idx = row_idx
                    break
            if quantity_col_idx is not None:
                break

        assert quantity_col_idx is not None, (
            "Could not find a Quantity column header (looked for "
            "'quantity', 'qty', 'ปริมาณ' in rows 1-15)."
        )

        # Collect quantity values from data rows below header
        zero_or_negative: list[str] = []
        for row_idx in range(header_row_idx + 1, ws.max_row + 1):
            cell = ws.cell(row=row_idx, column=quantity_col_idx)
            # Skip section header rows (text in column A like "--- section ---")
            cell_a = str(ws.cell(row=row_idx, column=1).value or "")
            if cell_a.startswith("---"):
                continue
            # Skip totals row
            if "grand total" in str(ws.cell(row=row_idx, column=1).value or "").lower():
                continue
            if cell.value is not None and isinstance(cell.value, (int, float)):
                if cell.value <= 0:
                    zero_or_negative.append(
                        f"Row {row_idx}: Quantity = {cell.value} (≤ 0)"
                    )

        assert len(zero_or_negative) == 0, (
            f"Found {len(zero_or_negative)} zero/negative quantity values:\n"
            + "\n".join(zero_or_negative[:10])
        )

        # Also ensure at least one numeric quantity exists (not all empty)
        positive_count = sum(
            1
            for row_idx in range(header_row_idx + 1, ws.max_row + 1)
            if isinstance(ws.cell(row=row_idx, column=quantity_col_idx).value, (int, float))
            and ws.cell(row=row_idx, column=quantity_col_idx).value > 0
        )
        assert positive_count >= 1, (
            "Expected at least one positive quantity value in BOQ, found none."
        )
