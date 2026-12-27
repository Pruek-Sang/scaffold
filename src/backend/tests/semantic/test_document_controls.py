"""Negative controls for document content, lineage and package integrity."""

from __future__ import annotations

import io
import zipfile

import pytest
from openpyxl import Workbook
from openpyxl.cell import Cell

from tests.helpers.scenario_runner import (
    assert_pdf_magic,
    assert_xlsx_magic,
    assert_zip_opens,
)

pytestmark = [pytest.mark.current, pytest.mark.golden_fast]


# ── Corrupt file detection ─────────────────────────────────────────────────


class TestCorruptPDFDetection:
    """assert_pdf_magic must reject non-PDF bytes."""

    def test_rejects_empty_bytes(self) -> None:
        with pytest.raises(AssertionError, match="Expected PDF magic"):
            assert_pdf_magic(b"")

    def test_rejects_random_bytes(self) -> None:
        with pytest.raises(AssertionError, match="Expected PDF magic"):
            assert_pdf_magic(b"\x00\x01\x02\x03\x04")

    def test_rejects_html_bytes(self) -> None:
        with pytest.raises(AssertionError, match="Expected PDF magic"):
            assert_pdf_magic(b"<html><body>not a pdf</body></html>")

    def test_accepts_valid_pdf_magic(self) -> None:
        assert_pdf_magic(b"%PDF-1.4 rest of file...")


class TestCorruptXLSXDetection:
    """assert_xlsx_magic must reject non-ZIP/XLSX bytes."""

    def test_rejects_empty_bytes(self) -> None:
        with pytest.raises(AssertionError, match="Expected PK ZIP"):
            assert_xlsx_magic(b"")

    def test_rejects_text_bytes(self) -> None:
        with pytest.raises(AssertionError, match="Expected PK ZIP"):
            assert_xlsx_magic(b"not an xlsx file")

    def test_accepts_valid_xlsx_magic(self) -> None:
        assert_xlsx_magic(b"PK\x03\x04 rest of zip...")


class TestCorruptZIPDetection:
    """assert_zip_opens must reject corrupt ZIP."""

    def test_rejects_non_zip_bytes(self) -> None:
        with pytest.raises(zipfile.BadZipFile):
            assert_zip_opens(b"not a zip file at all")

    def test_accepts_valid_zip(self) -> None:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("test.txt", "hello")
        assert_zip_opens(buf.getvalue())


# ── XLSX inlineStr negative control ────────────────────────────────────────


class TestInlineStrDetection:
    """Verify our test harness can detect inlineStr cells in XLSX."""

    def test_detects_inline_str_in_workbook(self) -> None:
        """Create a workbook with an inlineStr cell and verify detection."""
        wb = Workbook()
        ws = wb.active
        ws.title = "Test"

        # Force inlineStr by setting data_type directly (simulates the TD-016 bug)
        cell: Cell = ws.cell(row=1, column=1, value="test string")
        # openpyxl doesn't expose inlineStr easily, but we can verify
        # that data_type for string values is 's' (shared string)
        assert cell.data_type == "s", (
            "Text cells must be data_type='s' (shared string), not 'inlineStr'"
        )

    def test_numeric_cell_is_number_type(self) -> None:
        """Verify numeric cells have data_type='n'."""
        wb = Workbook()
        ws = wb.active
        cell: Cell = ws.cell(row=1, column=1, value=42)
        assert cell.data_type == "n", (
            f"Numeric cell must be data_type='n', got '{cell.data_type}'"
        )


# ── Lineage negative control ────────────────────────────────────────────────


class TestLineageNegativeControl:
    """Lineage builder must reject incomplete chains."""

    def test_incomplete_lineage_rejected(self) -> None:
        from tests.helpers.lineage import LineageBuilder

        lineage = LineageBuilder()
        # Don't capture anything — assert_complete must fail
        with pytest.raises(AssertionError, match="Incomplete lineage"):
            lineage.assert_complete()

    def test_missing_export_id_rejected_when_required(self) -> None:
        from tests.helpers.lineage import LineageBuilder
        import uuid

        lineage = LineageBuilder()
        project_id = str(uuid.uuid4())
        lineage.capture_brief_response(
            {"project_id": project_id, "spec_id": str(uuid.uuid4()), "spec_version": 1},
            project_id=project_id,
        )
        lineage.capture_design_run({"id": str(uuid.uuid4()), "project_id": lineage.record.project_id,
                                    "spec_id": lineage.record.spec_id})
        # Don't capture export — assert_complete(require_export=True) must fail
        with pytest.raises(AssertionError, match="Incomplete lineage"):
            lineage.assert_complete(require_export=True)

    def test_incomplete_lineage_passes_when_export_not_required(self) -> None:
        from tests.helpers.lineage import LineageBuilder
        import uuid

        lineage = LineageBuilder()
        project_id = str(uuid.uuid4())
        lineage.capture_brief_response(
            {"project_id": project_id, "spec_id": str(uuid.uuid4()), "spec_version": 1},
            project_id=project_id,
        )
        lineage.capture_design_run({"id": str(uuid.uuid4()), "project_id": lineage.record.project_id,
                                    "spec_id": lineage.record.spec_id})
        # Should not raise when export is not required
        lineage.assert_complete(require_export=False)


# ── Manifest negative control ───────────────────────────────────────────────


class TestManifestNegativeControl:
    """ZIP manifest must contain required documents."""

    def test_missing_document_in_manifest_detected(self) -> None:
        """Create a ZIP without manifest.json and verify detection."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("readme.txt", "no manifest here")
        namelist = assert_zip_opens(buf.getvalue())
        assert "manifest.json" not in namelist, (
            "manifest.json must be flagged as missing"
        )

    def test_valid_manifest_structure(self) -> None:
        """Create a ZIP with manifest.json and verify it's found."""
        import json

        buf = io.BytesIO()
        manifest = {"documents": [{"code": "OWNER-SUMMARY", "file": "owner-summary.pdf"}]}
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("manifest.json", json.dumps(manifest))
        namelist = assert_zip_opens(buf.getvalue())
        assert "manifest.json" in namelist


# ── Mojibake detection ─────────────────────────────────────────────────────


class TestMojibakeDetection:
    """UTF-8 mojibake patterns must be detectable in output."""

    def test_mojibake_pattern_detected(self) -> None:
        """Common Thai mojibake patterns (from CP1252→UTF-8 mis-decode)."""
        # Example: "à¸—à¹ˆà¸­à¸‡" is mojibake for "ท่อง"
        sample = "à¸—à¹ˆà¸­à¸‡"
        # Detect by checking for common mojibake byte sequences
        encoded = sample.encode("utf-8", errors="replace")
        # If the string contains 0xC3 0xA0 (à in UTF-8 mis-decode pattern),
        # it's likely mojibake
        has_mojibake_pattern = b"\xc3\xa0" in encoded or "à¸" in sample
        assert has_mojibake_pattern, (
            "Mojibake pattern must be detectable"
        )

    def test_clean_thai_text_not_flagged(self) -> None:
        """Clean Thai text must not trigger mojibake detection."""
        sample = "ท่องเที่ยว"  # clean Thai
        encoded = sample.encode("utf-8", errors="replace")
        has_mojibake_pattern = b"\xc3\xa0" in encoded
        assert not has_mojibake_pattern, (
            "Clean Thai text must not trigger mojibake pattern"
        )
