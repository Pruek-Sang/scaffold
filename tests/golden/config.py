"""
Golden Test Configuration
=========================
Shared constants and helpers for golden test infrastructure.

Reference: SCAFFOLD Artifact Golden Test Strategy v1.1
"""

from __future__ import annotations

from pathlib import Path

# ── Root directory for all golden test data ──────────────────────────────
GOLDEN_ROOT: Path = Path(__file__).resolve().parent

# ── Required file names per golden case ──────────────────────────────────
REQUIRED_CASE_FILES: frozenset[str] = frozenset({
    "input_brief.th.txt",
    "expected_extraction.json",
    "expected_cair.json",
    "expected_dxf_metrics.json",
    "expected_bim_metrics.json",
    "expected_xlsx_metrics.json",
    "expected_pdf_metrics.json",
    "expected_boq_metrics.json",
})

# ── CAIR schema version ──────────────────────────────────────────────────
CAIR_SCHEMA_VERSION: str = "1.1"

# ── Default language code ────────────────────────────────────────────────
DEFAULT_LANGUAGE: str = "th"
