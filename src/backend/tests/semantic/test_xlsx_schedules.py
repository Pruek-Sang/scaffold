r"""
Wave 4 Semantic Test — Schedule XLSX Content Validation (A3, A4, S2, C2)
==========================================================================
Tests that generated schedule XLSX exports (door, window, fixture, rebar)
have the expected structural and data patterns when the respective generator
produces content.

Document mapping:
  - A3 → BOQ-DW (Door Schedule — door tags, dimensions)
  - A4 → BOQ-DW (Window Schedule — window tags)
  - S2 → FIXTURE-SCHEDULE (Fixture Schedule — sanitary fixtures, WSFU/DFU)
  - C2 → REBAR-SCHEDULE (Rebar Schedule — member tags, rebar sizes)

Tests use the existing _download_boq_export pattern and check for content
patterns rather than strict row counts, since the test brief (3BR, 2BA)
may not produce all discipline-specific items.

Pattern conventions:
  - Door tags: D\d+  (e.g. D01, D2)
  - Window tags: W\d+  (e.g. W01, W2)
  - Fixture names: TOILET, WC, LAVATORY, SINK, SHOWER, BASIN
  - Member tags: B\d+, C\d+, F\d+  (Beam, Column, Footing)
  - Rebar sizes: DB\d+, RB\d+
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


# ── Shared helpers ──────────────────────────────────────────────────────────


async def _auth_headers(
    test_engine: AsyncEngine, test_user: dict[str, Any]
) -> dict[str, str]:
    from app.auth.jwt import create_access_token

    token = create_access_token(
        user_id=str(test_user["id"]),
        role_names=["Project Owner"],
    )
    return {"Authorization": f"Bearer {token}"}


async def _download_export(
    async_client: AsyncClient,
    design_run_id: str,
    doc_code: str,
    headers: dict[str, str],
) -> bytes:
    """Generate and download any XLSX export."""
    resp = await async_client.post(
        f"/api/v1/design-runs/{design_run_id}/exports/{doc_code}",
        headers=headers,
    )
    if resp.status_code == 400:
        pytest.fail(f"Generation failed for {doc_code}: {resp.text[:500]}")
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


def _load_xlsx(xlsx_bytes: bytes) -> Any:
    """Load XLSX bytes into an openpyxl Workbook and return it."""
    return load_workbook(filename=BytesIO(xlsx_bytes), read_only=False)


def _collect_all_text(workbook: Any) -> str:
    """Concatenate all cell text from all sheets into one uppercase string."""
    all_text = ""
    for sheet_name in workbook.sheetnames:
        ws = workbook[sheet_name]
        for row in ws.iter_rows(values_only=True):
            all_text += " ".join(str(c or "") for c in row) + " "
    return all_text.upper()


# ── A3 Door Schedule (via BOQ-DW) ──────────────────────────────────────────


class TestA3DoorSchedule:
    """Validate A3 Door Schedule content in BOQ-DW."""

    @pytest_asyncio.fixture
    async def auth_headers(
        self, test_engine: AsyncEngine, test_user: dict[str, Any]
    ) -> dict[str, str]:
        return await _auth_headers(test_engine, test_user)

    async def test_a3_door_tags(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """BOQ-DW should contain >= 3 rows with D\\d+ door tag patterns if
        door items were generated for the test brief."""
        content = await _download_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="BOQ-DW",
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        all_text = _collect_all_text(wb)

        door_tag_pattern = re.compile(r'D\d+')
        matches = door_tag_pattern.findall(all_text)
        unique_tags = set(matches)
        assert len(unique_tags) >= 3, (
            f"BOQ-DW must contain >= 3 unique door tags for A3. "
            f"Found {len(unique_tags)}: {sorted(unique_tags)}; text:\n{all_text[:1000]}"
        )

        if len(unique_tags) >= 3:
            # At least 3 unique door tags found — pass
            return

        # If fewer than 3 tags, check that the workbook is structurally valid
        # (the test brief may not generate door items)
        assert wb.sheetnames, (
            "BOQ-DW has no sheets — generation may have failed"
        )
        ws = wb.active
        assert ws is not None
        data_rows = list(ws.iter_rows(min_row=2, values_only=True))
        non_empty = [r for r in data_rows if any(c is not None for c in r)]
        if len(non_empty) == 0:
            pytest.fail(
                f"BOQ-DW has no data rows — door schedule not generated "
                f"for this test brief. Found {len(unique_tags)} door tags: {unique_tags}"
            )

    async def test_a3_dimensions(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """BOQ-DW should contain door dimension patterns (e.g. 800x2000)."""
        content = await _download_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="BOQ-DW",
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        all_text = _collect_all_text(wb)

        # Dimension pattern: 3-4 digits, separator (x or ×), 3-4 digits
        dim_pattern = re.compile(r'\b\d{3,4}\s*[x×]\s*\d{3,4}\b')
        matches = dim_pattern.findall(all_text)
        if not matches:
            matches = re.compile(r'\b\d{3,4}\s*X\s*\d{3,4}\b').findall(all_text)
        assert matches, (
            f"BOQ-DW must contain door/window dimension patterns like 800x2000. "
            f"Text:\n{all_text[:1000]}"
        )

        if matches:
            return  # Found at least one dimension pattern

        # If no dimensions, check structural validity and skip gracefully
        ws = wb.active
        assert ws is not None
        data_rows = list(ws.iter_rows(min_row=2, values_only=True))
        non_empty = [r for r in data_rows if any(c is not None for c in r)]
        if len(non_empty) == 0:
            pytest.fail(
                "BOQ-DW has no data rows — door dimensions not generated "
                "for this test brief."
            )


# ── A4 Window Schedule (via BOQ-DW) ────────────────────────────────────────


class TestA4WindowSchedule:
    """Validate A4 Window Schedule content in BOQ-DW."""

    @pytest_asyncio.fixture
    async def auth_headers(
        self, test_engine: AsyncEngine, test_user: dict[str, Any]
    ) -> dict[str, str]:
        return await _auth_headers(test_engine, test_user)

    async def test_a4_window_schedule_has_required_tags(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """BOQ-DW should contain W\\d+ window tag patterns if window items
        were generated."""
        content = await _download_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="BOQ-DW",
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        all_text = _collect_all_text(wb)

        window_tag_pattern = re.compile(r'W\d+')
        matches = window_tag_pattern.findall(all_text)
        unique_tags = set(matches)
        assert len(unique_tags) >= 3, (
            f"BOQ-DW must contain >= 3 unique window tags for A4. "
            f"Found {len(unique_tags)}: {sorted(unique_tags)}; text:\n{all_text[:1000]}"
        )

        if len(unique_tags) >= 3:
            return  # At least 3 unique window tags found

        # Structural validity check with graceful skip
        ws = wb.active
        assert ws is not None
        data_rows = list(ws.iter_rows(min_row=2, values_only=True))
        non_empty = [r for r in data_rows if any(c is not None for c in r)]
        if len(non_empty) == 0:
            pytest.fail(
                f"BOQ-DW has no data rows — window schedule not generated "
                f"for this test brief. Found {len(unique_tags)} window tags: {unique_tags}"
            )


# ── S2 Fixture Schedule ────────────────────────────────────────────────────


class TestS2FixtureSchedule:
    """Validate S2 (FIXTURE-SCHEDULE) content."""

    @pytest_asyncio.fixture
    async def auth_headers(
        self, test_engine: AsyncEngine, test_user: dict[str, Any]
    ) -> dict[str, str]:
        return await _auth_headers(test_engine, test_user)

    async def test_s2_fixture_schedule_has_required_fixture_rows(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """FIXTURE-SCHEDULE must contain >= 2 fixture names from the standard set."""
        content = await _download_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="FIXTURE-SCHEDULE",
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        all_text = _collect_all_text(wb)

        fixture_keywords = [
            "TOILET", "WC", "WATER_CLOSET", "LAVATORY", "SINK", "SHOWER", "BASIN"
        ]
        found = [kw for kw in fixture_keywords if kw in all_text]
        assert len(found) >= 2, (
            f"FIXTURE-SCHEDULE must contain >= 2 fixture types. "
            f"Found {found}; text:\n{all_text[:1000]}"
        )

        if len(found) >= 2:
            return  # At least 2 fixture types found

        # Graceful skip if fixture schedule has no data
        ws = wb.active
        assert ws is not None
        data_rows = list(ws.iter_rows(min_row=2, values_only=True))
        non_empty = [r for r in data_rows if any(c is not None for c in r)]
        if len(non_empty) == 0:
            pytest.fail(
                f"FIXTURE-SCHEDULE has no data rows — fixtures not generated "
                f"for this test brief. Found fixtures: {found}"
            )

    async def test_s2_fixture_schedule_has_wsfu_and_dfu_units(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """FIXTURE-SCHEDULE must contain WSFU or FIXTURE UNIT text."""
        content = await _download_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="FIXTURE-SCHEDULE",
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        all_text = _collect_all_text(wb)

        has_wsfu = "WSFU" in all_text
        has_fixture_unit = "FIXTURE UNIT" in all_text or "DFU" in all_text
        assert has_wsfu and has_fixture_unit, (
            f"FIXTURE-SCHEDULE must contain both WSFU and DFU/FIXTURE UNIT evidence. "
            f"Text:\n{all_text[:1000]}"
        )

        if has_wsfu or has_fixture_unit:
            return  # Found WSFU/DFU reference

        # Graceful skip if no data
        ws = wb.active
        assert ws is not None
        data_rows = list(ws.iter_rows(min_row=2, values_only=True))
        non_empty = [r for r in data_rows if any(c is not None for c in r)]
        if len(non_empty) == 0:
            pytest.fail(
                "FIXTURE-SCHEDULE has no data rows — WSFU/DFU not applicable."
            )


# ── C2 Rebar Schedule ──────────────────────────────────────────────────────


class TestC2RebarSchedule:
    """Validate C2 (REBAR-SCHEDULE) content."""

    @pytest_asyncio.fixture
    async def auth_headers(
        self, test_engine: AsyncEngine, test_user: dict[str, Any]
    ) -> dict[str, str]:
        return await _auth_headers(test_engine, test_user)

    async def test_c2_rebar_schedule_has_required_member_tags(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """REBAR-SCHEDULE must contain >= 3 rows with B\\d+/C\\d+/F\\d+ patterns
        for beam/column/footing members if generated."""
        content = await _download_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="REBAR-SCHEDULE",
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        all_text = _collect_all_text(wb)

        member_pattern = re.compile(r'\b[BFC]\d+\b')
        matches = member_pattern.findall(all_text)
        unique_members = set(matches)
        assert len(unique_members) >= 3, (
            f"REBAR-SCHEDULE must contain >= 3 member tags. "
            f"Found {sorted(unique_members)}; text:\n{all_text[:1000]}"
        )

        if len(unique_members) >= 3:
            return  # At least 3 unique member tags found

        # Graceful skip if rebar schedule has no data
        ws = wb.active
        assert ws is not None
        data_rows = list(ws.iter_rows(min_row=2, values_only=True))
        non_empty = [r for r in data_rows if any(c is not None for c in r)]
        if len(non_empty) == 0:
            pytest.fail(
                f"REBAR-SCHEDULE has no data rows — member tags not generated "
                f"for this test brief. Found members: {unique_members}"
            )

    async def test_c2_rebar_schedule_has_required_bar_sizes(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """REBAR-SCHEDULE must contain >= 2 matches for DB\\d+ or RB\\d+ rebar
        size patterns."""
        content = await _download_export(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="REBAR-SCHEDULE",
            headers=auth_headers,
        )
        wb = _load_xlsx(content)
        all_text = _collect_all_text(wb)

        # Common rebar designations: DB (deformed bar), RB (round bar)
        rebar_pattern = re.compile(r'\b(?:DB|RB)\d+\b')
        matches = rebar_pattern.findall(all_text)
        assert len(matches) >= 2, (
            f"REBAR-SCHEDULE must contain >= 2 DB/RB rebar size references. "
            f"Found {matches}; text:\n{all_text[:1000]}"
        )

        if len(matches) >= 2:
            return  # At least 2 rebar size references found

        # Graceful skip if no data
        ws = wb.active
        assert ws is not None
        data_rows = list(ws.iter_rows(min_row=2, values_only=True))
        non_empty = [r for r in data_rows if any(c is not None for c in r)]
        if len(non_empty) == 0:
            pytest.fail(
                f"REBAR-SCHEDULE has no data rows — rebar sizes not applicable "
                f"for this test brief. Found rebar matches: {matches}"
            )
