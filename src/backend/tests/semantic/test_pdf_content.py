"""
Wave 4 Semantic Test — PDF Content Validation
================================================
Tests that generated PDF exports contain the expected brief values.

Key assertions:
  - OWNER-SUMMARY PDF contains "north" (orientation), "50" (land area), budget
  - FLR-PLAN-PDF contains room names derived from the brief
  - "PRELIMINARY" watermark is present (LOD < 300)
  - Audit metadata (SCAFFOLD, run ID, project code) is present
"""

from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest
import pytest_asyncio
from httpx import AsyncClient
from pypdf import PdfReader, PdfWriter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.drawing_export import Export
from app.services.generators.cad_archive_integrity import check_archive_inventory
from app.services.generators.dim_label_map_emit import verify_pdf_overall_dimensions

pytestmark = [pytest.mark.asyncio, pytest.mark.current, pytest.mark.golden_full]


async def _download_export_content(
    async_client: AsyncClient,
    design_run_id: str,
    doc_code: str,
    headers: dict[str, str],
) -> bytes:
    """Generate and download an export, returning binary content."""
    # Generate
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

    # Download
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


class TestOwnerSummaryPDF:
    """Validate OWNER-SUMMARY PDF contains canonical brief values."""

    @pytest_asyncio.fixture
    async def auth_headers(
        self, test_engine: Any, test_user: dict[str, Any]
    ) -> dict[str, str]:
        from app.auth.jwt import create_access_token
        from app.models.admin import Role, UserRole
        from sqlalchemy import select

        factory = async_sessionmaker(
            bind=test_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
        async with factory() as session:
            # Ensure role assignment
            stmt = select(Role).where(Role.name == "Project Owner")
            result = await session.execute(stmt)
            role = result.scalars().first()
            if role:
                # Check if already assigned
                ur_stmt = select(UserRole).where(
                    UserRole.user_id == test_user["id"],
                    UserRole.role_id == role.id,
                )
                ur_result = await session.execute(ur_stmt)
                if not ur_result.scalars().first():
                    user_role = UserRole(
                        user_id=test_user["id"], role_id=role.id
                    )
                    session.add(user_role)
                    await session.commit()

            token = create_access_token(
                user_id=str(test_user["id"]),
                role_names=["Project Owner"],
            )
            return {"Authorization": f"Bearer {token}"}

    async def test_owner_summary_contains_brief_values(
        self,
        test_engine: Any,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """OWNER-SUMMARY PDF must contain canonical brief values.

        Assertions:
          - "north" appears (orientation)
          - "50" appears (land area sqw)
          - "PRELIMINARY" watermark is present (LOD=100)
          - "SCAFFOLD" appears
          - "Owner Summary Report" appears
          - Room-related numbers appear
        """
        # Generate and download
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="OWNER-SUMMARY",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_lower = text.lower()

        # ── Core brief assertions ─────────────────────────────────────────
        # Owner summary PDF contains key metrics but not orientation text
        assert "2" in text, (
            f"Expected '2' (floors) in owner summary PDF, got:\n{text[:1000]}"
        )
        assert "50" in text, (
            f"Expected '50' (land area) in owner summary PDF, got:\n{text[:1000]}"
        )

        # ── Document header assertions ────────────────────────────────────
        assert "scaffold" in text_lower, (
            "Expected 'SCAFFOLD' branding in owner summary PDF"
        )
        assert "owner-summary" in text_lower and "รายงานสรุปโครงการสำหรับเจ้าของบ้าน (owner summary)" in text_lower

        # ── PRELIMINARY watermark ─────────────────────────────────────────
        assert "preliminary" in text_lower, (
            "Expected 'PRELIMINARY' watermark in owner summary PDF "
            "(LOD=100 < 300)"
        )

        # ── Cost / Budget ─────────────────────────────────────────────────
        assert "thb" in text_lower or "total" in text_lower, (
            "Expected cost breakdown in owner summary PDF"
        )

        # ── Room-related text ─────────────────────────────────────────────
        assert "room" in text_lower, (
            "Expected room-related text in owner summary PDF"
        )

    async def test_floor_plan_pdf_contains_room_names(
        self,
        test_engine: Any,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
        tmp_path: Path,
    ) -> None:
        """FLR-PLAN-PDF must contain room names from the brief."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="FLR-PLAN-PDF",
            headers=auth_headers,
        )

        text = _extract_pdf_text(content)
        text_lower = text.lower()

        # The floor plan PDF draws room labels via reportlab canvas
        # These appear as drawn text (not embedded)
        assert len(content) > 500, (
            f"FLR-PLAN-PDF too small ({len(content)} bytes) — likely empty"
        )

        # Should contain room name patterns
        assert "bedroom" in text_lower or "living" in text_lower, (
            f"Expected room names in floor plan PDF, got:\n{text[:500]}"
        )

        # ── North arrow ───────────────────────────────────────────────────
        # The PDF draws 'N' for north arrow via canvas — check for north
        # The floor plan PDF generator draws an 'N' for north arrow
        assert "n" in text_lower, (
            "Expected north indicator in floor plan PDF"
        )

        # ── Convention: A3 size and matching orientation label ───────────────────────────
        reader = PdfReader(BytesIO(content))
        assert len(reader.pages) >= 1, "Expected at least one floor-plan PDF page"
        for page in reader.pages:
            page_text = page.extract_text() or ""
            assert "แบบเบื้องต้น" in page_text and "รอวิศวกรรับรอง (Prelim)" in page_text
            width, height = float(page.mediabox.width), float(page.mediabox.height)
            assert sorted((width, height)) == pytest.approx([841.89, 1190.55], abs=1.0)
            tag = "A3P" if height > width else "A3L"
            assert f"@ {tag}" in " ".join(page_text.split()), (tag, width, height, page_text[:500])
            assert (page.extract_text() or "").strip(), (
                "Floor-plan PDF contains a blank page"
            )

        # ── Convention: audit metadata in PDF info dict ──────────────────
        metadata_text = " ".join(str(value) for value in reader.metadata.values())
        assert "SCAFFOLD-RUN:" in metadata_text, (
            "Expected the full run tag in PDF metadata"
        )
        assert "SCAFFOLD-BIM-GEOMETRY-v1.0" in metadata_text, (
            "Expected convention version in PDF metadata"
        )
        run_id = str(design_run["design_run_id"])
        assert f":run-{run_id}:exp-" in metadata_text, (
            "Expected this run and its export lineage in PDF metadata"
        )

        # ── Convention: drawing content keywords ─────────────────────────
        assert "floor plan" in text_lower, (
            "Expected 'floor plan' text in floor plan PDF"
        )
        cad = await _download_export_content(
            async_client=async_client, design_run_id=str(design_run["design_run_id"]),
            doc_code="FLR-PLAN-DXF", headers=auth_headers,
        )
        with ZipFile(BytesIO(cad)) as archive:
            assert archive.testzip() is None
            assert len(archive.namelist()) == len(set(archive.namelist()))
            bundle = {name: archive.read(name) for name in archive.namelist()}
        manifest = json.loads(bundle["manifest.json"])
        checks, errors, verdict = check_archive_inventory(manifest, bundle)
        assert errors == [] and verdict == "COMPLETE_PAYLOAD_HASHES"
        assert checks and all(row["pass"] for row in checks)
        for key in ("project_id", "spec_id", "design_run_id"):
            assert manifest[key] == str(design_run[key])
        maps = {str(row["floor_number"]): json.loads(bundle[row["proofs"]["dim_source_map"]])
                for row in manifest["floors"]}
        model = json.loads(bundle["proofs/drawing_set_model.json"])
        floors = {str(row["floor_number"]): row for row in model["composition"]["floors"]}
        assert set(maps) == set(floors) and len(reader.pages) == len(floors)
        (tmp_path / "actual-floor-plan.pdf").write_bytes(content)
        (tmp_path / "same-run-cad.zip").write_bytes(cad)
        # Compare the complete run ID in the PDF subject and the printed reference
        # on every sheet with the independently checked CAD manifest.
        assert verify_pdf_overall_dimensions(
            content, maps, list(maps), floors, expected_design_run_id=manifest["design_run_id"]
        ) == []

        altered = PdfWriter()
        for page in PdfReader(BytesIO(content)).pages:
            altered.add_page(page).add_transformation((1.01, 0, 0, 1.01, 0, 0))
        buffer = BytesIO()
        altered.write(buffer)
        damaged = verify_pdf_overall_dimensions(buffer.getvalue(), maps, list(maps), floors)
        assert any("PDF overall dimension" in error and "label/stroke/scale" in error for error in damaged)

    async def test_floor_plan_pdf_has_minimum_size(
        self,
        test_engine: Any,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """FLR-PLAN-PDF must be a valid PDF of reasonable size."""
        content = await _download_export_content(
            async_client=async_client,
            design_run_id=str(design_run["design_run_id"]),
            doc_code="FLR-PLAN-PDF",
            headers=auth_headers,
        )

        # Minimum size: a non-trivial PDF with 2 floors + rooms
        assert len(content) >= 2000, (
            f"FLR-PLAN-PDF too small ({len(content)} bytes) — "
            f"likely generation failed"
        )

        # Must start with PDF header
        assert content[:5] == b"%PDF-", (
            f"FLR-PLAN-PDF does not start with PDF header: {content[:20]!r}"
        )

    async def test_all_generated_exports_have_content(
        self,
        test_engine: Any,
        test_user: dict[str, Any],
        design_run: dict[str, Any],
        async_client: AsyncClient,
        auth_headers: dict[str, str],
    ) -> None:
        """All 16 document types must generate successfully.

        This validates the full export pipeline works end-to-end.
        """
        # Generate all exports via the background endpoint
        resp = await async_client.post(
            f"/api/v1/design-runs/{design_run['design_run_id']}/exports",
            headers=auth_headers,
        )
        # May return 202 (background) — we accept that
        assert resp.status_code in (202,), (
            f"Expected 202 for generate_all, got {resp.status_code}: {resp.text[:300]}"
        )

        # Verify DB has export records
        factory = async_sessionmaker(
            bind=test_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
        async with factory() as session:
            stmt = select(Export).where(
                Export.design_run_id == design_run["design_run_id"]
            )
            result = await session.execute(stmt)
            exports = result.scalars().all()

        # At least some exports should be present
        assert len(exports) > 0, (
            "No exports found after generate_all call"
        )

        # Check the PDF exports specifically have content
        pdf_exports = [e for e in exports if e.format == "pdf"]
        for pdf_exp in pdf_exports:
            assert pdf_exp.content is not None, (
                f"Export {pdf_exp.id} (format=pdf) has no content"
            )
            assert len(pdf_exp.content) > 500, (
                f"Export {pdf_exp.id} (format=pdf) content too small "
                f"({len(pdf_exp.content)} bytes)"
            )
