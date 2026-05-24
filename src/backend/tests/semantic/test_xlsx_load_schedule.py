"""
Wave 4 Semantic Test — E2 Load Schedule XLSX Content Validation
=================================================================
Tests that the E2 (LOAD-SCHEDULE) XLSX export has the expected structure
for an electrical load schedule, including circuit columns, positive load
values, and wire size patterns.

Key assertions:
  - openpyxl.load_workbook succeeds
  - Header contains >= 3 of circuit/load/current/wire/breaker
  - At least 5 numeric values > 0 in the load (Power/Current) column
  - Text contains mm² patterns for wire sizing
"""

from __future__ import annotations

import re
from io import BytesIO
from typing import Any

import pytest
import pytest_asyncio
from httpx import AsyncClient
from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = [pytest.mark.asyncio, pytest.mark.current, pytest.mark.golden_full]

DOC_CODE = "LOAD-SCHEDULE"
REQUIRED_CIRCUIT_TERMS = ["circuit", "load", "current", "wire", "breaker"]
MIN_CIRCUIT_TERMS = 3
MIN_LOAD_VALUES = 5


async def _auth_headers(
    test_engine: AsyncEngine, test_user: dict[str, Any]
) -> dict[str, str]:
    from app.auth.jwt import create_access_token

    token = create_access_token(
        user_id=str(test_user["id"]),
        role_names=["Project Owner"],
    )
    return {"Authorization": f"Bearer {token}"}


async def _download_schedule_export(
    async_client: AsyncClient,
    design_run_id: str,
    doc_code: str,
    headers: dict[str, str],
) -> bytes:
    """Generate and download a schedule XLSX export."""
    resp = await async_client.post(
        f"/api/v1/design-runs/{design_run_id}/exports/{doc_code}",
        headers=headers,
    )
    if resp.status_code == 400:
        pytest.fail(f"Schedule generation failed for {doc_code}: {resp.text[:500]}")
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
        f"Schedule download failed for {doc_code}: {download_resp.status_code}"
    )
    return download_resp.content


def _load_xlsx(xlsx_bytes: bytes) -> Any:
    """Load XLSX bytes into an openpyxl Workbook and return it."""
    return load_workbook(filename=BytesIO(xlsx_bytes), read_only=False)


def _collect_all_text(workbook: Any) -> str:
    """Concatenate all cell text from all sheets into one string."""
    all_text = ""
    for sheet_name in workbook.sheetnames:
        ws = workbook[sheet_name]
        for row in ws.iter_rows(values_only=True):
            all_text += " ".join(str(c or "") for c in row) + " "
    return all_text


# ── Test class ────────────────────────────────────────────────────────────────


class TestE2LoadSchedule:
    """Validate E2 (LOAD-SCHEDULE) XLSX content structure."""

    @pytest_asyncio.fixture
    async def auth_headers(
        self, test_engine: AsyncEngine, test_user: dict[str, Any]
    ) -> dict[str, str]:
        return await _auth_headers(test_engine, test_user)

    async def test_e2_parses(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """LOAD-SCHEDULE XLSX must open successfully with openpyxl.load_workbook."""
        content = await _download_schedule_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code=DOC_CODE,
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        assert len(wb.sheetnames) >= 1, (
            f"Expected at least 1 sheet, got {len(wb.sheetnames)}: {wb.sheetnames}"
        )

    async def test_e2_circuit_columns(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Header row must contain >= 3 of circuit/load/current/wire/breaker."""
        content = await _download_schedule_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code=DOC_CODE,
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        ws = wb.active
        if ws is None:
            ws = wb[wb.sheetnames[0]]

        # Scan header area (rows 1-15) for circuit terms
        all_text = ""
        for row in ws.iter_rows(min_row=1, max_row=15, values_only=True):
            all_text += " ".join(str(c or "").lower() for c in row) + " "

        found_terms = [t for t in REQUIRED_CIRCUIT_TERMS if t in all_text]
        assert len(found_terms) >= MIN_CIRCUIT_TERMS, (
            f"Expected >= {MIN_CIRCUIT_TERMS} of {REQUIRED_CIRCUIT_TERMS} "
            f"in load schedule header, found {len(found_terms)}: {found_terms}. "
            f"Header text: {all_text[:400]}"
        )

    async def test_e2_load_values_positive(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Load schedule must have >= 5 numeric values > 0 in load-related columns.

        This scans the first numeric column after the header area that
        contains plausibly large values (Power in Watts or Current in Amps)
        and counts positive values.
        """
        content = await _download_schedule_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code=DOC_CODE,
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        ws = wb.active
        if ws is None:
            ws = wb[wb.sheetnames[0]]

        # Identify column indices with numeric headers related to load/current/power
        header_vals: list[str] = []
        for col_idx in range(1, ws.max_column + 1):
            val = str(ws.cell(row=6, column=col_idx).value or "").lower()
            header_vals.append(val)

        # Find load-related columns: Power (W), Current (A), and similar
        load_keywords = ["power", "current", "load", "watt", "amp"]
        load_col_indices = [
            idx + 1
            for idx, h in enumerate(header_vals)
            if any(kw in h for kw in load_keywords)
        ]

        if not load_col_indices:
            # Fallback: scan all numeric columns after row 6 for positive values
            load_col_indices = list(range(1, ws.max_column + 1))

        # Count positive numeric values in load columns
        positive_values: list[float] = []
        for row_idx in range(7, ws.max_row + 1):
            for col_idx in load_col_indices:
                cell = ws.cell(row=row_idx, column=col_idx)
                if cell.value is not None and isinstance(cell.value, (int, float)):
                    if cell.value > 0:
                        positive_values.append(float(cell.value))

        assert len(positive_values) >= MIN_LOAD_VALUES, (
            f"Expected at least {MIN_LOAD_VALUES} positive load values, "
            f"found {len(positive_values)}. "
            f"Load columns detected: {load_col_indices} (headers: {header_vals})"
        )

    async def test_e2_wire_size_with_unit(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """Load schedule text must contain mm² patterns for wire sizing."""
        content = await _download_schedule_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code=DOC_CODE,
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        all_text = _collect_all_text(wb)

        # Pattern: number followed by mm² (with or without space)
        mm2_pattern = re.compile(r'\b\d+\s*mm[\^2²]', re.IGNORECASE)
        matches = mm2_pattern.findall(all_text)

        assert len(matches) >= 1, (
            f"Expected at least one mm² wire size pattern in load schedule. "
            f"Text sample: {all_text[:500]}"
        )

        # Also verify at least one numeric value precedes the mm² pattern
        # (not just a bare "mm²" reference)
        numeric_mm2 = re.compile(r'\b\d+\s*mm[\^2²]', re.IGNORECASE)
        assert numeric_mm2.search(all_text) is not None, (
            f"No numeric wire size (e.g. '2.5 mm²') found in load schedule. "
            f"Text sample: {all_text[:500]}"
        )
