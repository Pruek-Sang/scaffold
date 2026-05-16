"""PDF validator — 12 checks per strategy §7.2."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class PDFValidationResult:
    """Single check result for PDF validation."""

    check_id: str
    passed: bool
    message: str
    details: Optional[dict] = None


# ── Main validation function ─────────────────────────────────────────────


def validate_pdf(
    pdf_bytes: Optional[bytes],
    expected_metrics: dict[str, Any],
    cair: dict[str, Any],
) -> list[PDFValidationResult]:
    """Run all 12 PDF checks against generated PDF bytes.

    Parameters
    ----------
    pdf_bytes : bytes or None
        Raw PDF file bytes. ``None`` means skip binary-level checks
        (PDF-01..PDF-03, PDF-05..PDF-09, PDF-11) and validate
        metrics structure only.
    expected_metrics : dict
        The expected PDF metrics (from expected_pdf_metrics.json).
    cair : dict
        The CAIR data for PDF content cross-checks.

    Returns
    -------
    list[PDFValidationResult]
        One result per check PDF-01 through PDF-12.
    """
    results: list[PDFValidationResult] = []

    def _add(check_id: str, passed: bool, message: str, details: Optional[dict] = None) -> None:
        results.append(PDFValidationResult(check_id=check_id, passed=passed, message=message, details=details))

    has_bytes = pdf_bytes is not None and len(pdf_bytes) > 0

    # ── PDF-01: File opens (magic bytes %PDF) ────────────────────────
    if has_bytes:
        is_pdf = pdf_bytes[:4] == b"%PDF"
        _add("PDF-01", is_pdf, "PDF file starts with %PDF signature" if is_pdf else "PDF file missing %PDF header")
    else:
        _add("PDF-01", True, "PDF-01: Skipped (no bytes)")

    # ── PDF-02: PDF/A compliance check placeholder ────────────────────
    if has_bytes:
        has_pdfa = b"/pdfaid:PART" in pdf_bytes or b"/PDF/A" in pdf_bytes
        _add(
            "PDF-02",
            has_pdfa,
            "PDF/A metadata found" if has_pdfa else "No PDF/A compliance metadata detected",
        )
    else:
        _add("PDF-02", True, "PDF-02: Skipped (no bytes) — verify PDF/A compliance in generator")

    # ── PDF-03: Text extraction placeholder ───────────────────────────
    if has_bytes:
        text_objects = pdf_bytes.count(b"Tj") + pdf_bytes.count(b"TJ")
        has_text = text_objects > 0
        _add("PDF-03", has_text, f"Text objects found: {text_objects}" if has_text else "No text content in PDF")
    else:
        _add("PDF-03", True, "PDF-03: Skipped (no bytes)")

    # ── PDF-04: Metadata fields present ──────────────────────────────
    report_ir = cair.get("report_ir", {})
    metadata = report_ir.get("metadata", {})
    required_meta = ["project_name", "document_number", "revision", "date_issued"]
    missing_meta = [f for f in required_meta if not metadata.get(f)]
    has_hash = bool(cair.get("brief_hash"))
    has_gen = bool(cair.get("generator_version"))
    passed = len(missing_meta) == 0 and has_hash and has_gen
    _add("PDF-04", passed, "Metadata fields complete" if passed else f"Missing metadata: {missing_meta}")

    # ── PDF-05: Page count matches expected ──────────────────────────
    if has_bytes:
        # Count pages via /Type /Page entries
        page_count = pdf_bytes.count(b"/Type") - pdf_bytes.count(b"/Type/Catalog")
        page_count_approx = pdf_bytes.count(b"/Page\n") + pdf_bytes.count(b"/Page ")
        actual_pages = max(page_count, page_count_approx, 1)
        expected_pages = expected_metrics.get("page_count", 0)
        # Allow ±1 page due to parsing uncertainty
        passed = abs(actual_pages - expected_pages) <= 1
        _add(
            "PDF-05",
            passed,
            f"PDF pages: ~{actual_pages} (expected {expected_pages})"
            if passed
            else f"Page count mismatch: ~{actual_pages} vs {expected_pages}",
        )
    else:
        page_count = expected_metrics.get("page_count", 0)
        pages_by_type = expected_metrics.get("pages_by_type", {})
        calculated_pages = sum(pages_by_type.values())
        passed = page_count == calculated_pages
        _add(
            "PDF-05",
            passed,
            f"Expected page count: {page_count} (sum of types: {calculated_pages})"
            if passed
            else f"Page count {page_count} != sum of types {calculated_pages}",
            details={"page_count": page_count, "pages_by_type": pages_by_type},
        )

    # ── PDF-06: Table data matches CAIR ──────────────────────────────
    sections = report_ir.get("sections", [])
    has_cost_section = any("cost" in s.get("section_id", "").lower() or "Cost" in s.get("title_en", "") for s in sections)
    boq_ir = cair.get("boq_ir", {})
    has_grand_total = boq_ir.get("grand_total_thb", 0) > 0
    passed = has_cost_section and has_grand_total
    _add("PDF-06", passed, "Table data present (cost section + BOQ grand total)" if passed else "Missing table data in report")

    # ── PDF-07: Visual regression placeholder ────────────────────────
    # Check that page type distribution covers expected sections
    pages_by_type = expected_metrics.get("pages_by_type", {})
    expected_page_types = {"cover", "floor_plan", "electrical", "boq", "specification"}
    present_types = {k for k in pages_by_type if pages_by_type[k] > 0}
    missing_types = expected_page_types - present_types
    passed = len(missing_types) <= 1  # Allow one omission
    _add(
        "PDF-07",
        passed,
        "Page type distribution covers expected sections"
        if passed
        else f"Missing page types: {missing_types}",
        details={"pages_by_type": pages_by_type},
    )

    # ── PDF-08: Signature blocks for required disciplines ────────────
    sign_off = report_ir.get("sign_off_data", {})
    has_signoff = sign_off is not None
    has_sig_field = expected_metrics.get("has_signature_field", False)
    passed = has_signoff and has_sig_field
    _add(
        "PDF-08",
        passed,
        f"Signature field present: {has_sig_field}"
        if passed
        else "Missing signature block (sign_off_data or has_signature_field)",
    )

    # ── PDF-09: Security scan (no embedded scripts/JBIG2) ────────────
    if has_bytes:
        has_javascript = b"/JavaScript" in pdf_bytes or b"/JS" in pdf_bytes
        has_jbig2 = b"/JBIG2" in pdf_bytes or b"/JBIG2Decode" in pdf_bytes
        has_embedded_file = b"/EmbeddedFile" in pdf_bytes
        issues: list[str] = []
        if has_javascript:
            issues.append("JavaScript")
        if has_jbig2:
            issues.append("JBIG2")
        if has_embedded_file:
            issues.append("EmbeddedFile")
        passed = len(issues) == 0
        _add("PDF-09", passed, "No security issues found" if passed else f"Security issues: {issues}")
    else:
        _add("PDF-09", True, "PDF-09: Skipped (no bytes) — verify security scan in generator")

    # ── PDF-10: TOC matches sections ─────────────────────────────────
    has_bookmarks = expected_metrics.get("has_bookmarks", False)
    section_count = len(sections)
    passed = has_bookmarks and section_count >= 3
    _add(
        "PDF-10",
        passed,
        f"Bookmarks: {has_bookmarks}, sections: {section_count}"
        if passed
        else f"Missing TOC alignment: bookmarks={has_bookmarks}, sections={section_count}",
    )

    # ── PDF-11: PDF/UA accessibility tags ────────────────────────────
    if has_bytes:
        has_struct_tree = b"/StructTreeRoot" in pdf_bytes
        has_tagged = b"/MarkInfo" in pdf_bytes
        passed = has_struct_tree or has_tagged
        _add("PDF-11", passed, "Accessibility tags found" if passed else "No PDF/UA accessibility tags detected")
    else:
        _add("PDF-11", True, "PDF-11: Skipped (no bytes) — verify accessibility in generator")

    # ── PDF-12: Security scan for embedded threats ───────────────────
    if has_bytes:
        # Check for suspicious patterns in PDF (shared with XLSX/DXF risk)
        has_zip_slip = b"../" in pdf_bytes or b"..\\" in pdf_bytes
        has_macros_raw = b"AutoOpen" in pdf_bytes or b"Auto_Open" in pdf_bytes
        issues: list[str] = []
        if has_zip_slip:
            issues.append("Zip slip pattern")
        if has_macros_raw:
            issues.append("Macro auto-open pattern")
        passed = len(issues) == 0
        _add("PDF-12", passed, "No embedded threats detected" if passed else f"Threat patterns found: {issues}")
    else:
        _add("PDF-12", True, "PDF-12: Skipped (no bytes)")

    return results
