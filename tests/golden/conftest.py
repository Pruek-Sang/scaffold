"""
Golden Test Harness — Conftest
================================
Provides shared fixtures and utility functions for all golden tests.

All golden test data lives under ``tests/golden/cases/<case_name>/``.
Each case directory must contain at minimum:

- ``input_brief.th.txt``       — Thai-language input brief
- ``expected_extraction.json``  — NLP extraction result
- ``expected_cair.json``        — Canonical Artifact IR
- ``expected_dxf_metrics.json`` — DXF output metrics
- ``expected_bim_metrics.json`` — BIM metrics
- ``expected_xlsx_metrics.json``— XLSX export metrics
- ``expected_pdf_metrics.json`` — PDF export metrics
- ``expected_boq_metrics.json`` — BOQ metrics

Reference: SCAFFOLD Artifact Golden Test Strategy v1.1
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

GOLDEN_ROOT: Path = Path(__file__).resolve().parent
REPO_ROOT: Path = GOLDEN_ROOT.parents[1]
BACKEND_ROOT: Path = REPO_ROOT / "src" / "backend"

if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


# ── Fixtures ──────────────────────────────────────────────────────────────


@pytest.fixture
def golden_cases_dir() -> Path:
    """Path to the ``cases/`` directory containing all golden test cases."""
    return GOLDEN_ROOT / "cases"


@pytest.fixture
def validators_dir() -> Path:
    """Path to the ``validators/`` directory (validators are built later)."""
    return GOLDEN_ROOT / "validators"


@pytest.fixture
def thai_residential_small(golden_cases_dir: Path) -> dict[str, Any]:
    """Load the first golden test case — a small 2-story Thai house.

    Returns a dict with all expected data keyed by semantic name.
    """
    case_dir = golden_cases_dir / "thai_residential_small"
    return {
        "input_brief": (
            case_dir / "input_brief.th.txt"
        ).read_text(encoding="utf-8").strip(),
        "expected_extraction": json.loads(
            (case_dir / "expected_extraction.json").read_text(encoding="utf-8")
        ),
        "expected_cair": json.loads(
            (case_dir / "expected_cair.json").read_text(encoding="utf-8")
        ),
        "expected_dxf_metrics": json.loads(
            (case_dir / "expected_dxf_metrics.json").read_text(encoding="utf-8")
        ),
        "expected_bim_metrics": json.loads(
            (case_dir / "expected_bim_metrics.json").read_text(encoding="utf-8")
        ),
        "expected_xlsx_metrics": json.loads(
            (case_dir / "expected_xlsx_metrics.json").read_text(encoding="utf-8")
        ),
        "expected_pdf_metrics": json.loads(
            (case_dir / "expected_pdf_metrics.json").read_text(encoding="utf-8")
        ),
        "expected_boq_metrics": json.loads(
            (case_dir / "expected_boq_metrics.json").read_text(encoding="utf-8")
        ),
    }


# ── Helper functions ──────────────────────────────────────────────────────


def load_golden_case(case_name: str) -> dict[str, Any]:
    """Generic loader for any golden case by name.

    Scans ``tests/golden/cases/<case_name>/`` and loads every ``.txt`` and
    ``.json`` file, keyed by the file's stem (name without extension).

    Parameters
    ----------
    case_name : str
        Directory name under ``tests/golden/cases/``.

    Returns
    -------
    dict[str, Any]
        Keys are file stems (e.g. ``"input_brief"``, ``"expected_cair"``);
        values are the parsed content (string for ``.txt``, dict for ``.json``).
    """
    case_dir = GOLDEN_ROOT / "cases" / case_name
    if not case_dir.is_dir():
        msg = f"Golden case directory not found: {case_dir}"
        raise FileNotFoundError(msg)

    result: dict[str, Any] = {"name": case_name}
    for f in sorted(case_dir.iterdir()):
        if f.is_file():
            # Custom stem: for .th.txt files, store as "input_brief" (no .th)
            if f.suffix == ".txt":
                stem = f.stem  # e.g. "input_brief.th"
                if stem.endswith(".th"):
                    stem = stem[:-3]  # remove ".th" suffix
                result[stem] = f.read_text(encoding="utf-8").strip()
            elif f.suffix == ".json":
                result[f.stem] = json.loads(f.read_text(encoding="utf-8"))
    return result


def discover_golden_cases() -> list[str]:
    """Discover all golden case directory names.

    A directory is considered a valid golden case if it contains at least
    an ``input_brief.th.txt`` file.

    Returns
    -------
    list[str]
        Sorted list of case directory names.
    """
    cases_dir = GOLDEN_ROOT / "cases"
    if not cases_dir.is_dir():
        return []

    return sorted(
        d.name
        for d in cases_dir.iterdir()
        if d.is_dir() and (d / "input_brief.th.txt").exists()
    )
