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

from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO
from typing import Any

import pytest
import pytest_asyncio
from httpx import AsyncClient
from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = [pytest.mark.asyncio, pytest.mark.current]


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


class TestXLSXCellTypeIntegrity:
    """TD-016 regression: ensure no inlineStr cells in XLSX output.

    The read-excel-file (npm) library does not support t="inlineStr".
    All numeric cells must be data_type='n' (number), not 's' or 'inlineStr'.
    All text cells must be data_type='s' (shared string), not 'inlineStr'.
    """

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

    async def test_boq_arch_numeric_cells_are_number_type(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """BOQ-ARCH inputs are numeric and Amount is an exact Excel formula.

        This is a regression test for TD-016: the read-excel-file npm
        library fails on cells with t="inlineStr". Numeric cells must
        be proper Excel number cells (data_type='n'). Phase 28H requires the
        Amount column to retain the numeric cache on priced rows. Measured
        rows pending a quote must retain the conditional formula and its label.
        """
        content = await _download_boq_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="BOQ-ARCH",
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        ws = wb["BOQ-ARCH"]
        assert wb.active.title == "แบบ ปร.4"

        # Find the header row to locate numeric columns
        header_row_idx = None
        for row_idx in range(1, 15):
            row_vals = [str(ws.cell(row=row_idx, column=c).value or "").lower()
                        for c in range(1, 10)]
            if "quantity" in " ".join(row_vals):
                header_row_idx = row_idx
                break

        assert header_row_idx is not None, (
            "Could not find header row with 'quantity' in BOQ-ARCH"
        )

        # Check data rows: Quantity and Unit Price are numeric inputs; Amount
        # is the locked satang-rounded Quantity x Unit Price formula for that row.
        numeric_violations: list[str] = []
        formula_violations: list[str] = []
        cached = load_workbook(BytesIO(content), data_only=True)["BOQ-ARCH"]
        checked_rows = 0
        for row_idx in range(header_row_idx + 1, ws.max_row + 1):
            cell_no = ws.cell(row=row_idx, column=1)
            # A BOQ item row is identified by its numeric sequence number.
            # Section headers, spacer rows, totals, and disclaimers are not
            # item rows and therefore do not carry per-row Amount formulas.
            if cell_no.value is None or cell_no.data_type != "n":
                continue

            for col_idx in (5, 7):  # Quantity, Unit Price
                cell = ws.cell(row=row_idx, column=col_idx)
                if cell.value is not None and cell.data_type != "n":
                    numeric_violations.append(
                        f"Row {row_idx}, Col {col_idx}: "
                        f"value={cell.value!r}, data_type={cell.data_type!r}"
                    )

            amount_cell = ws.cell(row=row_idx, column=8)
            checked_rows += 1
            qty = ws.cell(row_idx, 5).value
            price = ws.cell(row_idx, 7).value
            total = cached.cell(row_idx, 8).value
            assert type(qty) in (int, float) and qty > 0
            if ws.cell(row_idx, 9).value == "UNPRICED":
                assert price is None and total == "รอราคา"
                assert ws.cell(row_idx, 10).value and ws.cell(row_idx, 11).value
                expected_formula = f'=IF(ISNUMBER(G{row_idx}),ROUND(E{row_idx}*G{row_idx},2),"รอราคา")'
            else:
                assert type(price) in (int, float) and type(total) in (int, float)
                assert Decimal(str(total)) == (Decimal(str(qty)) * Decimal(str(price))).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                expected_formula = f"=ROUND(E{row_idx}*G{row_idx},2)"
            if (
                amount_cell.data_type != "f"
                or str(amount_cell.value).upper() != expected_formula.upper()
            ):
                formula_violations.append(
                    f"Row {row_idx}, Col 8: value={amount_cell.value!r}, "
                    f"data_type={amount_cell.data_type!r}, "
                    f"expected={expected_formula!r}"
                )

        assert len(numeric_violations) == 0, (
            "TD-016 regression: Found non-numeric cells in BOQ-ARCH "
            "numeric columns:\n" + "\n".join(numeric_violations[:10])
        )
        assert checked_rows > 0
        assert len(formula_violations) == 0, (
            "Phase 28H regression: BOQ-ARCH Amount cells must use the exact "
            "satang-rounded Quantity x Unit Price formula:\n"
            + "\n".join(formula_violations[:10])
        )

    async def test_boq_arch_no_inline_str_cells(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """No cell in BOQ-ARCH XLSX may have data_type='inlineStr'.

        This is the primary TD-016 blocker test.
        """
        for doc_code in ["BOQ-ARCH", "BOQ-ELEC", "BOQ-SAN", "BOQ-CONC", "BOQ-DW"]:
            content = await _download_boq_export(
                async_client=async_client,
                design_run_id=str(design_run["design_run_id"]),
                doc_code=doc_code,
                headers=auth_headers,
            )
            wb = _load_xlsx(content)
            ws = wb.active

            inline_str_cells: list[str] = []
            for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
                for cell in row:
                    if cell.data_type == "inlineStr":
                        inline_str_cells.append(
                            f"{doc_code}: cell {cell.coordinate} "
                            f"value={cell.value!r}"
                        )

            assert len(inline_str_cells) == 0, (
                f"TD-016 BLOCKER: Found inlineStr cells in {doc_code}:\n"
                + "\n".join(inline_str_cells[:5])
            )

    async def test_schedule_xlsx_no_inline_str_cells(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Schedule XLSX (load, fixture, rebar) must have no inlineStr cells."""
        for doc_code in ["LOAD-SCHEDULE", "FIXTURE-SCHEDULE", "REBAR-SCHEDULE"]:
            content = await _download_boq_export(
                async_client=async_client,
                design_run_id=str(design_run["design_run_id"]),
                doc_code=doc_code,
                headers=auth_headers,
            )
            wb = _load_xlsx(content)
            ws = wb.active

            inline_str_cells: list[str] = []
            for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
                for cell in row:
                    if cell.data_type == "inlineStr":
                        inline_str_cells.append(
                            f"{doc_code}: cell {cell.coordinate} "
                            f"value={cell.value!r}"
                        )

            assert len(inline_str_cells) == 0, (
                f"TD-016 BLOCKER: Found inlineStr cells in {doc_code}:\n"
                + "\n".join(inline_str_cells[:5])
            )

    async def test_boq_numeric_format_preserved(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Numeric cells in BOQ must have a proper number_format set.

        Verifies that price and quantity cells have formatting like
        '#,##0.00' rather than 'General' or '@' (text).
        """
        content = await _download_boq_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="BOQ-ARCH",
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        ws = wb.active

        # Find header row
        header_row_idx = None
        for row_idx in range(1, 15):
            row_vals = [str(ws.cell(row=row_idx, column=c).value or "").lower()
                        for c in range(1, 10)]
            if "quantity" in " ".join(row_vals):
                header_row_idx = row_idx
                break

        assert header_row_idx is not None

        # Check price/quantity cells have non-text number_format
        bad_format: list[str] = []
        for row_idx in range(header_row_idx + 1, ws.max_row + 1):
            cell_no = ws.cell(row=row_idx, column=1)
            if cell_no.value is None or cell_no.data_type not in ("n",):
                continue
            for col_idx in (5, 7, 8):
                cell = ws.cell(row=row_idx, column=col_idx)
                if cell.data_type == "n" and cell.number_format in ("@", "General"):
                    bad_format.append(
                        f"Row {row_idx}, Col {col_idx}: "
                        f"number_format={cell.number_format!r}"
                    )

        assert len(bad_format) == 0, (
            "Numeric cells with text/generic format:\n"
            + "\n".join(bad_format[:5])
        )
