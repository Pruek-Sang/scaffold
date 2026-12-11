"""
Wave 4 Semantic Test — Electrical PDF Content (E1 SLD, E3 Lighting, E4 Receptacle)
====================================================================================
Tests that generated electrical PDFs contain expected content:
  - E1 SLD: breaker info, panel schedule columns, grounding mention
  - E3 Lighting RCP: parser check if generator exists
  - E4 Receptacle Plan: parser check if generator exists

Key assertions:
  - E1 (SLD) parses as valid PDF with >= 1 page
  - E1 contains amperage or breaker keywords (\\d{2,3}A, BREAKER, MCB, MCCB)
  - E1 panel schedule has CIRCUIT/LOAD/WIRE column headers
  - E1 grounding system mentioned (TN-C-S, TN-S, GROUND, EARTH)
  - E3 / E4 parse if generators are registered
"""

from __future__ import annotations

import re
import json
import uuid
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from httpx import AsyncClient
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A0, A1, A2, A3, landscape, portrait
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.services.exports import ExportService, _build_generator_input
from app.services.generators.lighting_rcp_generator import LightingRCPGenerator, RCPLayoutCapacityError

from tests.helpers.format_validators import validate_pdf_format
from tests.helpers.document_semantic_expectations import validate_document_semantics
from tests.helpers.report_rcp_pdf import assert_rcp_pdf_source, room_outline_paths

pytestmark = [pytest.mark.asyncio, pytest.mark.current]

# Panel schedule column keywords (at least 2 of 3 must appear)
PANEL_COLUMN_KEYWORDS: list[str] = ["CIRCUIT", "LOAD", "WIRE"]

# Amperage / breaker pattern
AMPERAGE_PATTERN = re.compile(r"\d{2,3}A")
BREAKER_KEYWORDS: list[str] = ["BREAKER", "MCB", "MCCB"]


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


class TestE1SLDPDF:
    """Validate E1 Single Line Diagram PDF content."""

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

    async def test_e1_parses(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """E1 (SLD) must parse as a valid PDF with >= 1 page."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="SLD",
            headers=auth_headers,
        )

        assert content[:5] == b"%PDF-", (
            f"E1 PDF does not start with PDF header: {content[:20]!r}"
        )
        reader = PdfReader(BytesIO(content))
        assert len(reader.pages) >= 1, (
            f"Expected >= 1 page in E1 PDF, got {len(reader.pages)}"
        )

    async def test_e1_contains_breaker_info(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """E1 PDF must contain breaker/amperage information."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="SLD",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_upper = text.upper()

        # Check for amperage pattern like "16A", "20A", "32A"
        has_amperage = bool(AMPERAGE_PATTERN.search(text))

        # Check for breaker keywords
        has_breaker_keyword = any(
            kw in text_upper for kw in BREAKER_KEYWORDS
        )

        assert has_amperage or has_breaker_keyword, (
            f"Expected amperage pattern ({AMPERAGE_PATTERN.pattern}) or "
            f"breaker keywords ({BREAKER_KEYWORDS}) in E1 PDF, "
            f"got:\n{text[:1000]}"
        )

    async def test_e1_panel_schedule_columns(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """E1 PDF panel schedule must contain CIRCUIT/LOAD/WIRE columns."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="SLD",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_upper = text.upper()

        found_keywords = [
            kw for kw in PANEL_COLUMN_KEYWORDS if kw in text_upper
        ]
        assert len(found_keywords) >= 2, (
            f"Expected >= 2 of panel schedule keywords "
            f"{PANEL_COLUMN_KEYWORDS} in E1 PDF, "
            f"found only {found_keywords} in:\n{text[:1000]}"
        )

    async def test_e1_grounding_mentioned(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """E1 PDF must mention grounding system type."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="SLD",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_upper = text.upper()

        grounding_terms = ["TN-C-S", "TN-S", "GROUND", "EARTH", "GROUNDING"]
        found_grounding = [t for t in grounding_terms if t in text_upper]

        assert len(found_grounding) >= 1, (
            f"Expected grounding system mention in E1 PDF, "
            f"found none of {grounding_terms} in:\n{text[:1000]}"
        )


class TestE3LightingPDF:
    """Validate E3 Lighting RCP PDF as a required current document."""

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

    async def test_e3_lighting_rcp_has_fixture_and_room_content(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
        tmp_path: Path,
    ) -> None:
        """E3 must contain real lighting RCP content, not just an openable PDF."""
        resp = await async_client.post(
            f"/api/v1/design-runs/{design_run['design_run_id']}/exports/E3",
            headers=auth_headers,
        )

        if resp.status_code == 400:
            pytest.fail(
                "E3 Lighting RCP generator not yet implemented "
                "(justified gap — milestone M3.5, target 2026-09-30)"
            )

        assert resp.status_code in (200, 201), (
            f"Expected 200/201 for E3, got {resp.status_code}: {resp.text[:300]}"
        )

        body = resp.json()
        export_id = body["id"]

        download_resp = await async_client.get(
            f"/api/v1/exports/{export_id}/download",
            headers=auth_headers,
        )
        assert download_resp.status_code == 200, (
            f"E3 download failed: {download_resp.status_code}"
        )

        content = download_resp.content
        assert content[:5] == b"%PDF-", (
            f"E3 PDF does not start with PDF header: {content[:20]!r}"
        )
        factory = async_sessionmaker(test_engine, expire_on_commit=False)
        async with factory() as session:
            records = await ExportService()._load_generation_data(
                session, uuid.UUID(str(design_run["design_run_id"]))
            )
            source = _build_generator_input(*records)
        source.export_id = uuid.UUID(export_id)
        before = asdict(source)
        metadata = body["metadata"]
        (tmp_path / "actual-rcp.pdf").write_bytes(content)
        (tmp_path / "actual-rcp-source.json").write_text(json.dumps(before, default=str, indent=2), encoding="utf-8")
        (tmp_path / "actual-rcp-export.json").write_text(json.dumps(body, indent=2), encoding="utf-8")
        validate_pdf_format(content, expected_paper_size=metadata["sheet_size"])
        evidence = assert_rcp_pdf_source(content, source, metadata)
        (tmp_path / "actual-rcp-readback.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")

        # A smaller sheet can physically fit at a lower drawing scale.
        issued_max_scale = max(page["drawing_scale"] for page in metadata["pages"])
        for size, paper in (("A3", A3), ("A2", A2), ("A1", A1), ("A0", A0)):
            if size == metadata["sheet_size"]:
                break
            for orientation in (portrait, landscape):
                try:
                    smaller = await LightingRCPGenerator()._generate_on_sheet(source, size, orientation(paper))
                except RCPLayoutCapacityError:
                    continue
                alternate_pages = smaller.metadata["pages"]
                assert max(page["drawing_scale"] for page in alternate_pages) > issued_max_scale
                assert_rcp_pdf_source(smaller.content, source, smaller.metadata)
        assert asdict(source) == before

        scaled = PdfWriter()
        for page in PdfReader(BytesIO(content)).pages:
            scaled.add_page(page).add_transformation((1.01, 0, 0, 1.01, 0, 0))
        altered = BytesIO()
        scaled.write(altered)
        with pytest.raises(AssertionError, match="RCP_PHYSICAL_ROOM_SCALE"):
            assert_rcp_pdf_source(altered.getvalue(), source, metadata)

        import pymupdf

        with pymupdf.open(stream=content, filetype="pdf") as drawing:
            outline = room_outline_paths(drawing[0])[0]
            drawing[0].add_redact_annot(outline["rect"])
            drawing[0].apply_redactions(images=0, text=0, graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED)
            missing = drawing.tobytes()
        with pytest.raises(AssertionError, match="RCP_ROOM_OUTLINES"):
            assert_rcp_pdf_source(missing, source, metadata)
        validate_document_semantics(content, "E3")
        reader = PdfReader(BytesIO(content))
        assert len(reader.pages) >= 1, (
            f"Expected >= 1 page in E3 PDF, got {len(reader.pages)}"
        )
        text = _extract_pdf_text(content)
        text_upper = text.upper()
        assert "NO RCP DATA AVAILABLE" not in text_upper, (
            f"E3 generated a no-data sheet instead of lighting proof:\n{text[:1000]}"
        )
        for term in ["LIGHTING", "FIXTURE", "ROOM"]:
            assert term in text_upper, f"E3 missing required term {term!r}:\n{text[:1200]}"
        assert "SWITCH" in text_upper or " S " in text_upper, (
            f"E3 must include switch evidence. Text:\n{text[:1200]}"
        )
        assert "CEILING" in text_upper or "RCP" in text_upper, (
            f"E3 must identify reflected ceiling plan context. Text:\n{text[:1200]}"
        )


class TestE4ReceptaclePDF:
    """Validate E4 Receptacle Plan PDF as a required current document."""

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

    async def test_e4_receptacle_plan_has_outlet_circuit_and_gfci_content(
        self,
        test_engine: AsyncEngine,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """E4 prints the frozen outlet circuit assignments and named protective devices."""
        resp = await async_client.post(
            f"/api/v1/design-runs/{design_run['design_run_id']}/exports/E4",
            headers=auth_headers,
        )

        if resp.status_code == 400:
            pytest.fail(
                "E4 Receptacle Plan generator not yet implemented "
                "(justified gap — milestone M3.5, target 2026-09-30)"
            )

        assert resp.status_code in (200, 201), (
            f"Expected 200/201 for E4, got {resp.status_code}: {resp.text[:300]}"
        )

        body = resp.json()
        export_id = body["id"]

        download_resp = await async_client.get(
            f"/api/v1/exports/{export_id}/download",
            headers=auth_headers,
        )
        assert download_resp.status_code == 200, (
            f"E4 download failed: {download_resp.status_code}"
        )

        content = download_resp.content
        assert content[:5] == b"%PDF-", (
            f"E4 PDF does not start with PDF header: {content[:20]!r}"
        )
        validate_pdf_format(content, expected_paper_size="A3")
        validate_document_semantics(content, "E4")
        reader = PdfReader(BytesIO(content))
        assert len(reader.pages) >= 1, (
            f"Expected >= 1 page in E4 PDF, got {len(reader.pages)}"
        )
        text = _extract_pdf_text(content)
        text_upper = text.upper()
        assert "NO RECEPTACLE PLAN DATA AVAILABLE" not in text_upper, (
            f"E4 generated a no-data sheet instead of receptacle proof:\n{text[:1000]}"
        )
        for term in ["RECEPTACLE", "OUTLET", "CIRCUIT", "PANEL", "ROOM"]:
            assert term in text_upper, f"E4 missing required term {term!r}:\n{text[:1200]}"
        factory = async_sessionmaker(test_engine, expire_on_commit=False)
        async with factory() as session:
            records = await ExportService()._load_generation_data(session, uuid.UUID(str(design_run["design_run_id"])))
        composition = _build_generator_input(*records).dxf_composition
        assert composition is not None
        outlets = [device for device in composition.devices if device.device_type.lower() in {"receptacle", "outlet"}]
        assert outlets and any(outlet.requires_rcd for outlet in outlets)
        printed = " ".join(text.split())
        for outlet in outlets:
            assert outlet.label and outlet.circuit_id
            rcd = outlet.rcd_type if outlet.requires_rcd else None
            if outlet.requires_rcd:
                assert rcd, outlet.label
            expected = " / ".join(part for part in (outlet.label, rcd, outlet.circuit_id) if part)
            assert expected in printed, f"E4 missing source schedule row {expected!r}"
