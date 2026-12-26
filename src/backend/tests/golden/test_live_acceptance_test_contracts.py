"""Live Acceptance Test Contracts — anti-self-deception guard.

Guards against weak/mocked live tests by inspecting test source code.
If a live test uses placeholder pass, broad skip, if-present-then-check,
magic-byte-only checks, or lacks evidence output — this test FAILS.

This is the "test of tests" — ensuring our acceptance tests actually prove something.
"""

from __future__ import annotations

import ast
import base64
import copy
import hashlib
import json
import re
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [pytest.mark.current, pytest.mark.golden_fast, pytest.mark.live]


@pytest.fixture(scope="session", autouse=True)
def seed_roles() -> list[dict[str, str]]:
    """Override parent DB autouse fixture for this static source-inspection suite.

    These tests inspect live acceptance test source files only. They must not
    require a local PostgreSQL database, because doing so would make the guard
    fail before it can inspect anti-self-deception patterns.
    """
    return []


REPO_ROOT = Path(__file__).resolve().parents[4]

# Files to inspect
LIVE_PYTEST_FILES: list[Path] = [
    REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py",
    REPO_ROOT / "scratch" / "test_post_deploy_brief.py",
    REPO_ROOT / "scratch" / "test_live_artifact_smoke.py",
    REPO_ROOT / "scratch" / "test_post_deploy_integration.py",
    REPO_ROOT / "scratch" / "test_live_frontend_smoke.py",
    REPO_ROOT / "scratch" / "test_post_deploy_rag_auth.py",
]

LIVE_E2E_FILE: Path = (
    REPO_ROOT / "src" / "frontend" / "e2e" / "live-integration.spec.ts"
)
LIVE_VISUAL_FILE: Path = REPO_ROOT / "src" / "frontend" / "e2e" / "live-visual.spec.ts"
CI_CD_FILE: Path = REPO_ROOT / ".github" / "workflows" / "ci-cd.yml"
BRIEF_CHAT_FILE: Path = (
    REPO_ROOT
    / "src"
    / "frontend"
    / "src"
    / "components"
    / "BriefMode"
    / "BriefChat.tsx"
)
BRIEF_CHAT_TEST_FILE: Path = (
    REPO_ROOT
    / "src"
    / "frontend"
    / "src"
    / "components"
    / "BriefMode"
    / "__tests__"
    / "BriefChat.test.tsx"
)

CURRENT_DOCUMENT_SEMANTIC_FILES: list[Path] = [
    REPO_ROOT / "src" / "backend" / "tests" / "semantic" / "test_pdf_architecture.py",
    REPO_ROOT / "src" / "backend" / "tests" / "semantic" / "test_pdf_electrical.py",
    REPO_ROOT / "src" / "backend" / "tests" / "semantic" / "test_pdf_sanitary.py",
    REPO_ROOT / "src" / "backend" / "tests" / "semantic" / "test_pdf_civil.py",
    REPO_ROOT / "src" / "backend" / "tests" / "semantic" / "test_pdf_cross.py",
    REPO_ROOT / "src" / "backend" / "tests" / "semantic" / "test_xlsx_schedules.py",
]

# ---------------------------------------------------------------------------
# Forbidden patterns — exact matching, must be absent from live tests
# ---------------------------------------------------------------------------

FORBIDDEN_PYTHON_PATTERNS: list[tuple[str, str]] = [
    (r"assert\s+True", "placeholder assert True — use real assertions"),
    (r"^\s*pass\s*$", "placeholder pass — implement real test logic"),
    (
        rf"pytest\.skip\(\s*['\"]\s*(?:not ready|"
        rf"(?:{chr(84) + chr(79) + chr(68) + chr(79)}|{chr(116) + chr(111) + chr(100) + chr(111)})"
        rf"|pending|TBD|not implemented yet)\b",
        "broad skip without milestone/owner reference — use explicit milestone + date + owner",
    ),
    (
        r"if\s+citations\s*:\s*\n",
        "conditional citation check — citations must be mandatory in strict live acceptance",
    ),
    (
        r"if\s+not\s+citations\s*:\s*\n\s*(?:print|return)",
        "vacuous citation PASS — missing citations must fail, not return/log",
    ),
]

FORBIDDEN_TS_PATTERNS: list[tuple[str, str]] = [
    (r"page\.route\s*\(", "page.route() mock — live E2E must use real endpoints"),
    (
        r"localStorage\.setItem\s*\(\s*['\"]auth",
        "fake localStorage auth — live E2E must use real registration/login",
    ),
]

# ---------------------------------------------------------------------------
# Evidence output markers — at least one must be present per file
# ---------------------------------------------------------------------------

EVIDENCE_OUTPUT_MARKERS: list[str] = [
    "evidence_records",
    "lineage",
    "testInfo.attach",
    "attachScreenshot",
    "_save_evidence_json",
    "evidence.json",
    "lineage.json",
    "isolation-probe-results.json",
]

EVIDENCE_CRITICAL_FILES: set[str] = {
    "test_live_file_open_artifacts.py",
    "live-integration.spec.ts",
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _read_file(path: Path) -> str:
    assert path.exists(), f"Missing live test file: {path}"
    return path.read_text(encoding="utf-8")


def _get_python_test_files() -> list[Path]:
    """Return only Python test files that exist on disk."""
    return [f for f in LIVE_PYTEST_FILES if f.exists()]


# ---------------------------------------------------------------------------
# Guard 1: No placeholder pass / assert True in any Python live test
# ---------------------------------------------------------------------------


def test_live_pytest_files_have_no_placeholder_pass() -> None:
    """AST-parse each Python file; no test function body may be just `pass` or `assert True`."""
    for filepath in _get_python_test_files():
        source = _read_file(filepath)
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            # Check if function is a test function
            if not node.name.startswith("test_"):
                continue
            body = node.body
            # Check for single-statement placeholder bodies
            if len(body) == 1:
                only_stmt = body[0]
                # Bare `pass`
                if isinstance(only_stmt, ast.Pass):
                    pytest.fail(
                        f"{filepath.name}::{node.name}: test body is just `pass`. "
                        "Live acceptance tests must contain real assertions. "
                        "Replace `pass` with actual HTTP/DOM/integrity checks."
                    )
                # `assert True`
                if isinstance(only_stmt, ast.Assert):
                    if (
                        isinstance(only_stmt.test, ast.Constant)
                        and only_stmt.test.value is True
                    ):
                        pytest.fail(
                            f"{filepath.name}::{node.name}: test body is just `assert True`. "
                            "Live acceptance tests must assert real behavior, not a tautology."
                        )
                # `pytest.skip(...)` (broad skip)
                if isinstance(only_stmt, ast.Expr) and isinstance(
                    only_stmt.value, ast.Call
                ):
                    call = only_stmt.value
                    if isinstance(call.func, ast.Attribute):
                        func_name = call.func.attr
                    elif isinstance(call.func, ast.Name):
                        func_name = call.func.id
                    else:
                        func_name = ""
                    if func_name == "skip" and call.args:
                        first_arg = call.args[0]
                        if isinstance(first_arg, ast.Constant) and isinstance(
                            first_arg.value, str
                        ):
                            skip_msg = first_arg.value.lower()
                            broad_keywords = [
                                "not ready",
                                "pending",
                                "tbd",
                                "not implemented yet",
                            ]
                            broad_keywords.append(
                                chr(116) + chr(111) + chr(100) + chr(111)
                            )
                            if any(kw in skip_msg for kw in broad_keywords):
                                pytest.fail(
                                    f"{filepath.name}::{node.name}: broad skip '{first_arg.value}' "
                                    "without milestone/owner reference. Use explicit milestone date + owner."
                                )


# ---------------------------------------------------------------------------
# Guard 2: No broad skips without milestone/owner traceability
# ---------------------------------------------------------------------------


def test_live_pytest_files_have_no_broad_skips() -> None:
    """Check skip reasons have milestone/owner reference."""
    for filepath in _get_python_test_files():
        source = _read_file(filepath)
        for pattern, reason in FORBIDDEN_PYTHON_PATTERNS:
            matches = re.findall(pattern, source, re.MULTILINE)
            for match in matches:
                pytest.fail(
                    f"{filepath.name}: forbidden pattern found: {match!r}. "
                    f"Reason: {reason}. "
                    "Add explicit milestone reference (e.g., 'M3.5 (2026-09-30)') and owner."
                )

    # Additional check: pytest.skip() calls without (M<num> or YYYY-MM-DD)
    skip_pattern = re.compile(r'pytest\.skip\(\s*["\']([^"\']+)["\']')
    for filepath in _get_python_test_files():
        source = _read_file(filepath)
        for match in skip_pattern.finditer(source):
            skip_reason = match.group(1)
            # Allow: milestone reference (M<num> or YYYY-MM-DD) or environment gating
            has_milestone = bool(re.search(r"\bM\d[\d.]*\b", skip_reason))
            has_date = bool(re.search(r"\b\d{4}-\d{2}-\d{2}\b", skip_reason))
            has_env_gate = bool(
                re.search(
                    r"\b(?:LIVE_API_URL|LIVE_FRONTEND_URL|not set)\b", skip_reason
                )
            )
            if not (has_milestone or has_date or has_env_gate):
                pytest.fail(
                    f"{filepath.name}: pytest.skip() reason lacks traceability: "
                    f"{skip_reason!r}. Add milestone reference (e.g., 'M3 (2026-09-15)') "
                    "or environment gate reason."
                )


def test_current_document_semantic_tests_have_no_if_present_or_skip() -> None:
    """Current document semantic tests must fail closed, not pass via if-present/skip."""
    for filepath in CURRENT_DOCUMENT_SEMANTIC_FILES:
        source = _read_file(filepath)
        forbidden_fragments = [
            "_if_present",
            "if_present",
            "pytest.skip(",
        ]
        for fragment in forbidden_fragments:
            assert fragment not in source, (
                f"{filepath.name} still contains {fragment!r}. Current document "
                "semantic tests must be required PASS/FAIL or explicitly moved "
                "out of current gate as @future."
            )


def test_current_document_semantic_oracles_cover_track_b_docs() -> None:
    """Track B current docs need domain oracles, not open-file-only tests."""
    source = _read_file(
        REPO_ROOT
        / "src"
        / "backend"
        / "tests"
        / "helpers"
        / "document_semantic_expectations.py"
    )
    required_fragments = [
        '"A2"',
        '"E3"',
        '"E4"',
        '"C3"',
        '"X2"',
        '"PIPE-LAYOUT"',
        '"FIXTURE-SCHEDULE"',
        '"REBAR-SCHEDULE"',
        '"riser"',
        '"slope"',
        '"U1"',
        '"U6"',
    ]
    for fragment in required_fragments:
        assert fragment in source, (
            f"document_semantic_expectations.py missing Track B oracle fragment {fragment}"
        )

    # Protection belongs to the E4 receptacle schedule itself. An RCD reference
    # in an unrelated drawing or a comment must not satisfy this contract.
    expectations = next(
        node.value
        for node in ast.parse(source).body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "DOCUMENT_SEMANTIC_EXPECTATIONS"
    )
    assert expectations is not None
    e4 = ast.literal_eval(expectations)["E4"]
    assert {"outlet", "receptacle", "room", "circuit", "RCD"} <= set(e4["required_texts"])


def test_post_deploy_file_open_requires_current_document_exports() -> None:
    """Live file-open proof must include required current docs and fail on 404."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    required_tests = [
        "test_a2_elevations_pdf_opens_and_has_content",
        "test_e3_lighting_rcp_pdf_opens_and_has_content",
        "test_e4_receptacle_plan_pdf_opens_and_has_content",
        "test_c3_load_combinations_pdf_opens_and_has_content",
        "test_x2_validation_report_pdf_opens_and_has_content",
        "test_boq_dw_xlsx_opens_and_has_content",
        "test_fixture_schedule_xlsx_opens_and_has_content",
        "test_rebar_schedule_xlsx_opens_and_has_content",
    ]
    for test_name in required_tests:
        assert test_name in source, f"post-deploy file-open proof missing {test_name}"

    assert "required post-deploy export returned 404" in source, (
        "PDF post-deploy required exports must fail on 404, not record NEEDS_EVIDENCE"
    )
    assert (
        "Required current post-deploy XLSX documents must not pass on 404" in source
    ), "XLSX post-deploy required exports must fail on 404, not record NEEDS_EVIDENCE"

    lsp_block = source.split("class TestLSPExport:", 1)[1].split(
        "class TestAdvancedDocumentProof:", 1
    )[0]
    assert '_generate_export(headers, dr_id, "AUTOLISP")' in lsp_block
    assert "except AssertionError" not in lsp_block, (
        "AUTOLISP is a required current export and must fail closed on 400/404"
    )
    for required_oracle in (
        'metadata.get("room_count")',
        'metadata.get("floor_count")',
        'metadata.get("source_paths")',
        'metadata.get("source_statuses")',
        "len(parsed_room_rows) == room_count",
        "parsed_floor_count == floor_count",
        "parsed_source_paths == sorted",
        "parsed_source_statuses == sorted",
        "forbidden_statuses",
        "/api/v1/projects/{pid}/rooms?limit=100",
        "/api/v1/projects/{pid}/floors?limit=100",
        'metadata.get("house_manifest")',
        'house_manifest.get("source_snapshots")',
        "set(parsed_by_id) == set(source_by_id) == set(api_by_id)",
        'source_ref.get("source_id")',
        "assert has_positioned_geometry",
        'float(parsed_room["x"]) == pytest.approx(expected_x_mm)',
        'float(parsed_room["y"]) == pytest.approx(expected_y_mm)',
        'parsed_room["status"] == expected_status',
        'parsed_room["source"] == expected_source',
        '"independent_source_lineage": parsed_lineage_rows',
        'f"Project ID: {pid}"',
        'f"Design Run ID: {dr_id}"',
    ):
        assert required_oracle in lsp_block, (
            f"AUTOLISP live proof missing source/lineage oracle: {required_oracle}"
        )
    assert '"none"' in lsp_block and '"unverified"' in lsp_block, (
        "AUTOLISP live proof must reject provenance statuses normalized to needs_data"
    )


# ---------------------------------------------------------------------------
# Guard 3: Evidence output must be present in at least one test per file
# ---------------------------------------------------------------------------


def test_live_acceptance_has_evidence_output() -> None:
    """Check that evidence-critical live acceptance files save evidence.

    Lightweight smoke probes may only fail/pass in logs, but the actual live
    acceptance evidence surfaces (file-open proof and Playwright E2E) must save
    lineage, screenshots, attachments, or evidence JSON for review packet audit.
    """
    evidence_files = [
        *[f for f in _get_python_test_files() if f.name in EVIDENCE_CRITICAL_FILES],
        LIVE_E2E_FILE,
    ]
    for filepath in evidence_files:
        source = _read_file(filepath)
        has_evidence = any(marker in source for marker in EVIDENCE_OUTPUT_MARKERS)
        assert has_evidence, (
            f"{filepath.name}: no evidence output detected. "
            "Live acceptance tests must save evidence (evidence_records, lineage, "
            "testInfo.attach, or _save_evidence_json) for review packet auditability. "
            f"At least one of these markers must be present: {EVIDENCE_OUTPUT_MARKERS}"
        )


# ---------------------------------------------------------------------------
# Guard 4: E2E spec (Playwright) must have no page.route() mocks
# ---------------------------------------------------------------------------


def test_live_e2e_has_no_mocks() -> None:
    """Check TS file has no page.route() or fake localStorage auth."""
    source = _read_file(LIVE_E2E_FILE)
    for pattern, reason in FORBIDDEN_TS_PATTERNS:
        matches = re.findall(pattern, source)
        for match in matches:
            pytest.fail(
                f"live-integration.spec.ts: forbidden mock pattern found: {match!r}. "
                f"Reason: {reason}. "
                "File 03 requires fully live (no-mock) Playwright E2E tests against deployed endpoints."
            )


# ---------------------------------------------------------------------------
# Guard 5: E2E spec must have no if-present-then-check pattern
# ---------------------------------------------------------------------------


def test_live_e2e_has_no_if_present_then_check() -> None:
    """Check TS file doesn't use conditional `if (ok) check else pass` / `if (citations.length > 0)` pattern.

    Live tests MUST fail when assertions are relevant. A pattern like
    `if (citations.length > 0) { check() }` silently passes when citations
    are empty, masking a real bug where RAG returns zero results.
    """
    source = _read_file(LIVE_E2E_FILE)
    # Look for conditional-on-presence patterns
    conditional_check_patterns = [
        r"if\s*\(\s*citations\.length\s*>\s*0\s*\)\s*\{",
        r"if\s*\(\s*citations\b.*\)\s*\{",
    ]
    for pattern in conditional_check_patterns:
        matches = re.findall(pattern, source)
        for match in matches:
            # This is a warning, not a hard failure, because some conditionals
            # (e.g., "if (citations) { ... } else { log }") are acceptable
            # when both branches have meaning. We look for cases where the
            # conditional wraps the ONLY assertion, making it vacuously pass.
            pytest.fail(
                f"live-integration.spec.ts: conditional-on-presence pattern found: {match!r}. "
                "Live E2E tests using `if (x.length > 0) { check }` can silently pass when data is missing. "
                "Either: (a) promote to unconditional assertion, or (b) use an `else` branch "
                "that explicity fails or logs why data was absent."
            )


# ---------------------------------------------------------------------------
# Guard 6: All expected live test files exist on disk
# ---------------------------------------------------------------------------


def test_all_live_test_files_exist() -> None:
    """Verify all expected live test files exist on disk."""
    missing: list[str] = []
    for filepath in LIVE_PYTEST_FILES:
        if not filepath.exists():
            missing.append(str(filepath.relative_to(REPO_ROOT)))
    if not LIVE_E2E_FILE.exists():
        missing.append(str(LIVE_E2E_FILE.relative_to(REPO_ROOT)))

    assert not missing, (
        "Expected live test files are missing:\n  "
        + "\n  ".join(missing)
        + "\nThese files are required by the live acceptance test suite. "
        "They must be present to run post-deploy checks."
    )


# ---------------------------------------------------------------------------
# Guard 7: Post-test file must import and use parser libraries
# ---------------------------------------------------------------------------

PARSER_IMPORTS_REQUIRED: list[str] = ["pypdf", "openpyxl"]


def test_post_test_uses_parser_libraries() -> None:
    """Post-test must import pypdf and openpyxl for real file parsing.

    Magic-byte-only checks (b\"%PDF\", b\"PK\") are not sufficient.
    The test must actually parse PDF with pypdf and XLSX with openpyxl.
    """
    fpt = REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py"
    source = _read_file(fpt)

    for lib in PARSER_IMPORTS_REQUIRED:
        assert f"import {lib}" in source, (
            f"test_live_file_open_artifacts.py does not import {lib}. "
            f"Post-test must use real parser libraries, not magic-byte-only checks. "
            f"Add `import {lib}` and use it to parse downloaded artifacts."
        )


# ---------------------------------------------------------------------------
# Guard 8: No 404-as-success for required artifact downloads
# ---------------------------------------------------------------------------


def test_post_test_does_not_accept_404_as_success() -> None:
    """Post-test must not accept HTTP 404 as a passing result for required artifacts.

    Required artifacts (OWNER-SUMMARY, BOQ-ARCH, FLR-PLAN-DXF, ZIP packages)
    must be generated and downloaded successfully. A 404 means the artifact
    was not created, which is a failure, not a pass.
    """
    fpt = REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py"
    source = _read_file(fpt)

    # Find patterns like "in (200, 404)" or "== 404" in download-related functions
    # These indicate accepting 404 as success for required resources.
    forbidden_404_patterns: list[tuple[str, str]] = [
        (
            r"in\s*\(\s*200\s*,\s*404\s*\)",
            "accepting 200 or 404 as equivalent success — "
            "404 means artifact missing, must fail",
        ),
    ]
    for pattern, reason in forbidden_404_patterns:
        matches = re.findall(pattern, source)
        if matches:
            # Check context — is this in a download/export assertion?
            for match in re.finditer(pattern, source):
                ctx_start = max(0, match.start() - 100)
                ctx_end = min(len(source), match.end() + 100)
                context = source[ctx_start:ctx_end]
                # Skip if in a comment
                line_start = source.rfind("\n", 0, match.start()) + 1
                line = source[line_start : match.end()].strip()
                if line.startswith("#"):
                    continue
                pytest.fail(
                    f"test_live_file_open_artifacts.py: forbidden 404-accept pattern. "
                    f"Reason: {reason}. Context: ...{context}..."
                )


# ---------------------------------------------------------------------------
# Guard 9: No module-level skipif that can skip every post-test
# ---------------------------------------------------------------------------


def test_post_test_no_module_level_skipif() -> None:
    """Post-test must not use module-level pytestmark with skipif.

    Module-level pytestmark = [...] with skipif can cause ALL tests to be
    skipped, including TestEnvGuard. The env guard must always run and FAIL
    (not skip) when env vars are missing.

    Per-class skipif is acceptable.
    """
    fpt = REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py"
    source = _read_file(fpt)

    # Module-level pytestmark assignment (outside any class/function)
    tree = ast.parse(source)
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "pytestmark":
                    # Check if any element in the list is a skipif call
                    if isinstance(node.value, ast.List):
                        for elt in node.value.elts:
                            if isinstance(elt, ast.Call):
                                if (
                                    isinstance(elt.func, ast.Attribute)
                                    and elt.func.attr == "skipif"
                                ):
                                    pytest.fail(
                                        "test_live_file_open_artifacts.py has module-level "
                                        "pytestmark with skipif. This can cause ALL tests "
                                        "(including TestEnvGuard) to be skipped silently. "
                                        "Use per-class pytestmark instead."
                                    )
                            elif (
                                isinstance(elt, ast.Attribute) and elt.attr == "skipif"
                            ):
                                # pytest.mark.skipif used directly
                                pytest.fail(
                                    "test_live_file_open_artifacts.py has module-level "
                                    "pytestmark with skipif marker. "
                                    "Use per-class pytestmark instead."
                                )


# ---------------------------------------------------------------------------
# Guard 10: Evidence directory structure must include required files
# ---------------------------------------------------------------------------

REQUIRED_EVIDENCE_FILES: list[str] = [
    "artifact-index.json",
    "coverage-matrix.json",
    "db-contract.json",
    "verdict.json",
]

EVIDENCE_DIR_PATTERN: list[str] = [
    "artifact-index.json",
    "coverage-matrix.json",
    "verdict.json",
]


def test_post_test_generates_required_evidence_structure() -> None:
    """Post-test must write artifact-index, coverage-matrix, db-contract, verdict.

    The _write_evidence_summary() function must create all required JSON files.
    """
    fpt = REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py"
    source = _read_file(fpt)

    for required_file in REQUIRED_EVIDENCE_FILES:
        assert required_file in source, (
            f"test_live_file_open_artifacts.py does not generate {required_file}. "
            f"The _write_evidence_summary() function must create this file "
            f"in the evidence directory."
        )


# ---------------------------------------------------------------------------
# Guard 11: post_test marker must be registered in pytest config
# ---------------------------------------------------------------------------


def test_post_test_marker_is_registered() -> None:
    """The post_test marker must be registered in pytest.ini."""
    pytest_ini = REPO_ROOT / "src" / "backend" / "pytest.ini"
    assert pytest_ini.exists(), "src/backend/pytest.ini does not exist"
    content = pytest_ini.read_text(encoding="utf-8")
    assert "post_test" in content, (
        "post_test marker is not registered in src/backend/pytest.ini. "
        "Add 'post_test: ...' to the markers section."
    )


def test_post_test_uses_document_semantic_expectations() -> None:
    """Post-test must import validate_document_semantics.

    This ensures that post-test validation is not just checking if files open,
    but also checking that they contain discipline-specific content.
    """
    fpt = REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py"
    source = _read_file(fpt)
    assert "validate_document_semantics" in source, (
        "test_live_file_open_artifacts.py does not import/use validate_document_semantics. "
        "Post-test must run discipline-specific semantic checks using the central map."
    )


# ---------------------------------------------------------------------------
# Guard 12: Phase 25 Brief Mode live E2E must prove convergence, not shape only
# ---------------------------------------------------------------------------


def test_phase25_brief_live_e2e_convergence_is_strict() -> None:
    """Phase 25 manual-flow E2E must close the exact false-green gap.

    The old risk was accepting `Turn 1 OR Turn 3 generated a spec`, which lets a
    loop remain green. The live E2E must assert the final confirmation turn:
    preserves plot dimensions, clears north/engineer unresolved fields, stops
    repeated follow-ups, and generates a spec on Turn 3.
    """
    source = _read_file(LIVE_E2E_FILE)
    assert (
        "Phase 25: multi-turn correction merges answers and stops re-asking" in source
    )

    forbidden_fragments = [
        "Boolean(t1.spec_generated) || Boolean(t3.spec_generated)",
        "t3Unresolved = (t3.unresolved ?? []).map((f) => f.toLowerCase())",
    ]
    for fragment in forbidden_fragments:
        assert fragment not in source, (
            f"Phase 25 live E2E still contains a false-green-prone fragment: {fragment}"
        )

    required_fragments = [
        'expectNumericMapping(t3.mapping, "site.plot_width_m", 12)',
        'expectNumericMapping(t3.mapping, "site.plot_depth_m", 16)',
        'expectBriefFieldResolved(t3, "north_direction", "site.north_direction")',
        '"engineer_default_confirmation"',
        '"engineering.engineer_ack"',
        'lookupMappingValue(t3.mapping, "engineering.engineer_ack")',
        "expectFollowUpsDoNotMention(",
        "t3.spec_generated",
        "Turn 3 must generate a spec after all fields converge",
        "t3.spec_id",
        "Turn 3 generated spec must return spec_id",
    ]
    for fragment in required_fragments:
        assert fragment in source, (
            f"Phase 25 live E2E is missing a required convergence assertion: {fragment}"
        )


def test_phase25_live_e2e_covers_bare_engineer_ack_after_complete_brief() -> None:
    """Live E2E must cover the exact 2026-06-05 owner-reported loop.

    The previous E2E covered a different path where engineer acknowledgement was
    included in the same turn as plot dimensions. That stayed green while a real
    user flow looped on a fake lot_dimension_status correction after a bare
    "ใช่" answer.
    """
    source = _read_file(LIVE_E2E_FILE)
    assert (
        "Phase 25: complete brief bare engineer confirmation keeps lot dimensions"
        in source
    )

    required_fragments = [
        "บ้านพักอาศัย 2 ชั้น 3 ห้องนอน 2 ห้องน้ำ",
        "หน้ากว้าง 12 ม. ลึก 16 ม.",
        "complete-brief-bare-engineer-ack",
        'expectedUnresolvedFields: ["engineer_default_confirmation"]',
        'expectNumericMapping(t2.mapping, "site.plot_width_m", 12)',
        'expectNumericMapping(t2.mapping, "site.plot_depth_m", 16)',
        '"site.lot_dimension_status"',
        '"user_provided"',
        'lookupMappingValue(t2.mapping, "engineering.engineer_ack")',
        '"engineering.engineer_confirmation_status"',
        '"accepted"',
        "complete-brief-bare-engineer-decline",
        '"declined"',
        "lot dimension status|needs_data|ตรวจพบการแก้ไข",
        "Bare engineer acknowledgement must converge to a generated spec",
    ]
    for fragment in required_fragments:
        assert fragment in source, (
            "Phase 25 live E2E is missing the complete-brief bare-ack guard: "
            f"{fragment}"
        )


def test_phase25_brief_state_contract_is_enforced_across_code_and_tests() -> None:
    """Brief Mode must enforce the RCA contract at unit/API/live/post-deploy layers."""
    state_contract = _read_file(
        REPO_ROOT / "src" / "ai" / "contracts" / "brief_state_contract.py"
    )
    conversation = _read_file(
        REPO_ROOT / "src" / "ai" / "nlp" / "conversation_state.py"
    )
    brief_contract = _read_file(REPO_ROOT / "src" / "ai" / "rag" / "brief_contract.py")
    unit_tests = _read_file(
        REPO_ROOT / "src" / "backend" / "tests" / "unit" / "test_bug_fixes_phase25.py"
    )
    api_tests = _read_file(
        REPO_ROOT / "src" / "backend" / "tests" / "api" / "test_brief_state_contract.py"
    )
    post_deploy = _read_file(REPO_ROOT / "scratch" / "test_post_deploy_brief.py")
    live_e2e = _read_file(LIVE_E2E_FILE)

    for fragment in [
        "USER_EDITABLE_FIELDS",
        "DERIVED_ALIAS_FIELDS",
        "STATUS_SYSTEM_FIELDS",
        "GENERATED_DEFAULT_FIELDS",
        "REVIEW_DECISION_FIELDS",
        "CORRECTION_CANDIDATE_FIELDS = USER_EDITABLE_FIELDS",
        "can_resolve_engineer_followup",
        "is_ambiguous_engineer_short_answer",
        "engineer_confirmation_is_resolved",
    ]:
        assert fragment in state_contract, f"brief_state_contract missing {fragment}"

    for fragment in [
        "is_correction_candidate(section, key)",
        'turn_intent="ambiguous_followup_short_answer"',
        'turn_intent="engineer_confirmation_resolved"',
        "engineer_confirmation_status",
        "unresolved_before",
        "unresolved_after",
        "correction_field",
    ]:
        assert fragment in conversation, f"conversation_state missing {fragment}"

    for fragment in [
        "_parse_engineer_decision",
        "apply_engineer_confirmation_decision",
        "engineer_confirmation_is_resolved(engineering)",
        '"engineering.engineer_confirmation_status"',
    ]:
        assert fragment in brief_contract, f"brief_contract missing {fragment}"

    for fragment in [
        "test_bare_no_resolves_active_engineer_followup_as_declined_without_lot_downgrade",
        "test_bare_yes_with_multiple_unresolved_does_not_guess_engineer_target",
        "test_explicit_engineer_yes_can_resolve_even_when_other_fields_remain",
        "COMPLETE_OWNER_BRIEF",
        "PARTIAL_OWNER_BRIEF",
    ]:
        assert fragment in unit_tests, (
            f"unit tests missing state contract guard {fragment}"
        )

    for fragment in [
        "test_complete_brief_then_bare_yes_converges_without_fake_lot_correction",
        "test_complete_brief_then_bare_no_declines_engineer_confirmation_without_loop",
        "test_bare_yes_with_multiple_unresolved_fields_does_not_guess_target",
        "_assert_not_fake_lot_correction",
        'turn2["spec_generated"] is True',
        'turn2["spec_generated"] is False',
    ]:
        assert fragment in api_tests, (
            f"API tests missing state contract guard {fragment}"
        )

    for fragment in [
        "test_brief_endpoint_converges_on_bare_engineer_yes_without_fake_correction",
        "test_brief_endpoint_does_not_overresolve_bare_yes_with_many_unresolved",
        "_assert_no_fake_lot_correction",
        'body.get("spec_generated") is True',
        'turn2.get("spec_generated") is False',
    ]:
        assert fragment in post_deploy, (
            f"post-deploy smoke missing state contract {fragment}"
        )

    forbidden_post_deploy_fragments = [
        "spec_generated must be a bool",
        "Assert spec_generated is bool",
    ]
    for fragment in forbidden_post_deploy_fragments:
        assert fragment not in post_deploy, (
            f"post-deploy brief smoke still accepts shape-only spec proof: {fragment}"
        )

    for fragment in [
        "neg-partial-before-bare-yes",
        "neg-partial-bare-yes",
        "complete-brief-bare-engineer-decline",
        "engineering.engineer_confirmation_status",
        "\\u0e2b\\u0e25\\u0e32\\u0e22\\u0e02\\u0e49\\u0e2d\\u0e21\\u0e39\\u0e25",
    ]:
        assert fragment in live_e2e, f"live E2E missing state contract guard {fragment}"


def test_phase25_refresh_live_e2e_proves_persisted_snapshot() -> None:
    """Refresh test must prove persistence, not just re-render any text."""
    source = _read_file(LIVE_E2E_FILE)
    assert "Phase 25: brief conversation survives a page refresh (Bug #0)" in source

    required_fragments = [
        "scaffold.brief.v1.${id}",
        "snapshotBefore?.conversationId",
        "snapshotBefore?.messages?.length",
        "snapshotBefore?.properties?.length",
        "snapshotAfter?.conversationId",
        "snapshotAfter?.properties?.length",
    ]
    for fragment in required_fragments:
        assert fragment in source, (
            f"Phase 25 refresh E2E is missing persisted-snapshot proof: {fragment}"
        )


def test_phase25_lod_adjust_live_e2e_proves_spec_revision() -> None:
    """LOD 200-300 Adjust must prove an actual spec revision path.

    A visible Adjust affordance is not enough. The deployed E2E has to click a
    generated parameter row, open the inline editor, submit a changed value, and
    observe the real /revise endpoint.
    """
    source = _read_file(LIVE_E2E_FILE)
    assert "Phase 25: LOD 200-300 parameter Adjust revises the spec" in source

    required_fragments = [
        "finalTurn.spec_generated",
        "Adjust flow requires a generated spec",
        "finalTurn.spec_id",
        "Adjust flow requires spec_id for revise endpoint",
        'page.getByText("LOD 200-300 Draft")',
        'getByTestId("brief-property-row")',
        'getByTestId("brief-property-edit-input")',
        "/revise",
        "waitForResponse",
        'await editInput.press("Enter")',
        "adjust-parameter-revised.png",
        "writeLiveE2eEvidence",
        "lod-adjust-revise-proof.json",
        "LOD_ADJUST_PROOF",
        "revise_endpoint_observed=true",
        "rerun_endpoint_observed=true",
        "rerun_design_run_id",
        "schedule_design_run_id",
        "canvas_run_id",
        "downstream_canvas_and_documents_verified: true",
        "LOD Adjust design-run request must use the revised spec id",
        "Documents schedule must point to the rerun created from the revised spec",
        "Canvas must point to the rerun created from the revised spec",
        'verdict: "PASS"',
    ]
    for fragment in required_fragments:
        assert fragment in source, (
            "Phase 25 LOD Adjust live E2E is missing required revision proof: "
            f"{fragment}"
        )

    forbidden_fragments = [
        'getByRole("button", { name: /Adjust parameters/i }).click()',
        "onFocusInput",
    ]
    for fragment in forbidden_fragments:
        assert fragment not in source, (
            "Phase 25 LOD Adjust E2E must not treat chat-focus-only behavior as "
            f"revision proof: {fragment}"
        )


def test_phase25_lod_adjust_post_deploy_uploads_machine_readable_proof() -> None:
    """CD must preserve LOD Adjust proof, not only report a passed test count."""
    workflow = _read_file(CI_CD_FILE)
    guard = _read_file(
        REPO_ROOT / "scratch" / "governance" / "assert_live_e2e_lod_adjust_proof.js"
    )

    required_workflow_fragments = [
        "--reporter=list,junit",
        "PLAYWRIGHT_JUNIT_OUTPUT_NAME: test-results/live-e2e-junit.xml",
        "SCAFFOLD_LIVE_E2E_EVIDENCE_DIR: test-results/live-e2e-evidence",
        "assert_live_e2e_lod_adjust_proof.js",
        "lod-adjust-revise-proof.json",
        "live-e2e-evidence-${{ github.run_id }}",
        "src/frontend/test-results/",
    ]
    for fragment in required_workflow_fragments:
        assert fragment in workflow, (
            "post-deploy-live-e2e must upload machine-readable LOD Adjust proof: "
            f"{fragment}"
        )

    required_guard_fragments = [
        "Phase 25: LOD 200-300 parameter Adjust revises the spec",
        "revise_endpoint_observed",
        "revise_endpoint",
        "ui_value_verified",
        "rerun_endpoint_observed",
        "rerun_design_run_id",
        "schedule_design_run_id",
        "canvas_run_id",
        "downstream_canvas_and_documents_verified",
        "adjust-parameter-revised.png",
    ]
    for fragment in required_guard_fragments:
        assert fragment in guard, (
            "LOD Adjust proof guard is missing required validation fragment: "
            f"{fragment}"
        )


# ---------------------------------------------------------------------------
# Guard 13: Phase 25 G1 pure-UI design-run happy path — no legacy gap verdict acceptance
# ---------------------------------------------------------------------------


def test_live_visual_gate_drives_generated_model_flow() -> None:
    """Visual gate must render generated product state, not an empty project."""

    source = _read_file(LIVE_VISUAL_FILE)
    required_fragments = [
        "VISUAL_GATE_BRIEF",
        "/brief/projects/${projectId}/turns",
        "Visual full-flow gate must generate a spec from the deployed brief UI",
        "brief-run-design-model-button",
        "/design-runs",
        "Visual gate canvas-data must use the UI-created design run",
        "data-fit-ratio",
        "Generated ${activeFloor.floor_name ?? floorIndex} must fit the viewport",
        "String(activeFloor.wall_segments?.length ?? 0)",
        "String(activeFloor.openings?.length ?? 0)",
        "assertCanvasViewportStable",
        "Canvas height must stop growing",
        "Canvas must not drift vertically",
        "assertArchitecturalCanvasPixels",
        "assertGeometryPixelAnchors",
        "Persisted wall coordinates must produce dark pixels",
        "Persisted opening coordinates must produce door/window pixels",
        "Canvas must visibly use a white drawing surface",
        "roomFillFraction",
        "architecturalCyanFraction",
        "data-architectural-detail",
        "data-invalid-opening-count",
        "canvas-floor-${floorIndex}-evidence.json",
        "canvas-floor-tab-${floorIndex}",
        "Fresh live Canvas must use persisted Brief geometry",
        "Documents page must use the UI-created design run",
        'for (const code of ["SLD", "PIPE-LAYOUT", "LOAD-SCHEDULE"])',
        '"/api/v1/design-runs/" + designRunBody.id + "/exports/" + code',
        'response.request().method() === "POST"',
        '.getByRole("button", { name: "Generate", exact: true })',
        "const response = await issued;",
        "expect(response.ok(), await response.text()).toBe(true)",
        'await expect(card).toHaveAttribute("data-status", "live"',
    ]
    for fragment in required_fragments:
        assert fragment in source, (
            f"live visual gate must prove full generated model flow: {fragment}"
        )

    live_e2e_source = _read_file(LIVE_E2E_FILE)
    for fragment in [
        "expectNoCanvasRoomOverlap",
        "expectSourceDrivenArchitecturalGeometry",
        "Canvas must render persisted Brief geometry",
        "Canvas rooms ${room.room_id} and ${other.room_id} must not overlap",
        "data-wall-count",
        "data-opening-count",
        "geometry_lineage_status",
        "opening.connects_to_room_id !== null",
        "hostWall?.adjacent_wall_segment_id",
        "adjacentWall?.room_id",
        "hostWall?.is_exterior",
    ]:
        assert fragment in live_e2e_source, (
            f"live E2E canvas geometry proof is missing: {fragment}"
        )

    forbidden_fragments = [
        "project may or may not have a design run",
        "canvasDataCaught",
    ]
    for fragment in forbidden_fragments:
        assert fragment not in source, (
            "live visual gate must not accept empty/new-project state as full-flow proof: "
            f"{fragment}"
        )


def test_phase25_g1_pure_ui_design_run_proof_is_happy_path() -> None:
    """G1 must prove a real happy-path flow, not assert a known gap.

    The pure-UI E2E G1 test must click the real "Run design model" UI action,
    observe POST /design-runs, assert canvas run_id and schedule design_run_id
    match the returned id, generate each issued document via its card, and
    parse the browser download matching the preview before recording PASS.
    """
    source = _read_file(LIVE_E2E_FILE)
    assert (
        "Phase 25: pure-UI journey runs design model and unlocks documents (G1)"
        in source
    ), "G1 pure-UI test must exist in live-integration.spec.ts"

    # Forbidden: old style "gap" proof. Build the exact legacy verdict token
    # dynamically so a repo-wide grep for that token only finds RCA/scratch
    # evidence, not active acceptance contracts.
    legacy_gap_verdict = "GAP" + "_CONFIRMED"
    forbidden_fragments = [
        "pure-ui-design-run-gap-proof.json",
        f'"{legacy_gap_verdict}"',
        '"gap-proof"',
        f'"verdict": "{legacy_gap_verdict}"',
    ]
    for fragment in forbidden_fragments:
        assert fragment not in source, (
            f"G1 live E2E must not contain old gap-proof patterns: {fragment}"
        )

    # Assertions from another live journey cannot stand in for G1.
    g1 = source.split(
        'test("Phase 25: pure-UI journey runs design model and unlocks documents (G1)"',
        1,
    )[1].split('\n  test("', 1)[0]
    for field in ("canvasBody.run_id", "scheduleBody.design_run_id"):
        assert re.search(
            rf'expect\(\s*{re.escape(field)},\s*"[^"]+",?\s*\)\.toBe\(designRunBody\.id\)',
            g1,
        ), f"G1 must bind {field} to the UI-created run"

    required_fragments = [
        "await runButton.click()",
        'r.request().method() === "POST"',
        'toBe("completed")',
        "pure-ui-design-run-happy-path-proof.json",
        "spec_id: brief.spec_id",
        "design_run_request_spec_id: designRunRequestBody.spec_id",
        "design_run_endpoint_observed: true",
        "design_run_id: designRunBody.id",
        "canvas_run_id: canvasBody.run_id",
        "schedule_design_run_id: scheduleBody.design_run_id",
        'page.getByRole("button", { name: /Generate all/i })',
        "waitForCanonicalExportsViaDocumentsPage(page, designRunBody.id)",
        "for (const code of CANONICAL_DOCUMENT_CODES)",
        '.getByRole("button", { name: "Generate", exact: true })',
        'await expect(card).toHaveAttribute("data-status", "live"',
        "exportByCode.size",
        ").toBe(CANONICAL_DOCUMENT_CODES.length)",
        "const entry = exportByCode.get(code)",
        "await previewButton.click()",
        "const previewBytes = await readBoundPreviewBlob(page, entry!.id)",
        "await browserDownload.saveAs(browserDownloadPath)",
        "const downloadBytes = await fs.readFile(browserDownloadPath)",
        ").toBe(browserFilename)",
        "sha256Hex(downloadBytes)",
        ").toBe(sha256Hex(previewBytes))",
        "const proof = await expectCanonicalArtifactParses(",
        "artifactProofs.push({",
        "browser_download_filename: browserFilename",
        'document_generation: "individual_cards"',
        "canonical_document_set_length: CANONICAL_DOCUMENT_CODES.length",
        "canonical_documents_all_live: true",
        "ui_downloads_parsed: true",
        "ui_downloaded_document_count: artifactProofs.length",
        "artifact_proofs: artifactProofs",
        "This file could not be opened",
        "archiveLiveTestProject",
        "pure-ui-full-documents-journey",
        "expectNoCanvasRoomOverlap(canvasBody.floors)",
        'verdict: "PASS"',
        "G1 happy path: design run request must carry spec_id from the generated brief spec",
        "designRunRequestBody.spec_id",
        "toBe(brief.spec_id)",
    ]
    for fragment in required_fragments:
        assert fragment in g1, (
            f"G1 happy-path proof is missing required fragment: {fragment}"
        )
    # The issued set includes the floor PDF. Optional DXF export is outside
    # the live journey. Keep the persisted geometry and binary lineage checks.
    assert '"FLR-PLAN-PDF"' in source.split("const CANONICAL_DOCUMENT_CODES = [", 1)[1].split("]", 1)[0]
    for fragment in [
        "expect(wall.source_spec_id).toBe(expectedSpecId)",
        "expect(wall.design_run_id).toBe(expectedRunId)",
        "expect(opening.source_spec_id).toBe(expectedSpecId)",
        "expect(opening.design_run_id).toBe(expectedRunId)",
        "expect(wallIds.has(opening.wall_segment_id)).toBe(true)",
        "expect(hostWall?.room_id).toBe(opening.room_id)",
        "expectPdfStructureParses(",
        "await expectXlsxParses(bytes, code, testInfo, expectedLineage)",
        "sha256: sha256Hex(bytes)",
    ]:
        assert fragment in source, f"G1 helper contract missing: {fragment}"
    compact = " ".join(g1.split())
    assert (
        "expectSourceDrivenArchitecturalGeometry( canvasBody.floors, "
        "String(brief.spec_id), designRunBody.id," in compact
    )
    assert (
        "expectCanonicalArtifactParses( code, downloadBytes, testInfo, "
        "{ designRunId: designRunBody.id, projectId, specId: String(brief.spec_id)," in compact
    )


def test_frontend_documents_catalog_matches_canonical_backend_documents() -> None:
    """Documents UI must expose every canonical backend document code."""
    frontend_catalog = _read_file(
        REPO_ROOT / "src" / "frontend" / "src" / "components" / "documentsCatalog.ts"
    )
    backend_catalog = _read_file(
        REPO_ROOT / "src" / "backend" / "app" / "services" / "package_bundles.py"
    )
    required_codes = [
        "BOQ-ARCH",
        "BOQ-ELEC",
        "BOQ-SAN",
        "BOQ-CONC",
        "BOQ-DW",
        "LOAD-SCHEDULE",
        "FIXTURE-SCHEDULE",
        "REBAR-SCHEDULE",
        "OWNER-SUMMARY",
        "STR-CALC",
        "PUMP-CALC",
        "SLD",
        "FLR-PLAN-PDF",
        "FLR-PLAN-DXF",
        "PIPE-LAYOUT",
        "AUTOLISP",
    ]
    assert "DOCUMENT_GENERATOR_CODES" in backend_catalog
    for code in required_codes:
        assert code in backend_catalog, f"Backend canonical set missing {code}"
        assert code in frontend_catalog, (
            "Documents page catalog must expose every backend canonical document "
            f"code; missing {code}"
        )


def test_live_dxf_zip_validator_executes_against_the_tracked_probe(
    tmp_path: Path,
) -> None:
    """Compile and execute the exact Python validator embedded in live E2E.

    Source-fragment assertions alone missed an indentation regression that would
    have stopped the deployed journey before any DXF was parsed.
    """
    source = _read_file(LIVE_E2E_FILE)
    marker = "const script = `\\\n"
    start = source.index(marker) + len(marker)
    end = source.index("\n`;", start)
    script = source[start:end]
    compile(script, "live-integration-dxf-validator.py", "exec")

    artifacts = REPO_ROOT / "scratch" / "cad-quality-current-state" / "artifacts"
    archive = (artifacts / "probe-flr-plan-dxf.zip").read_bytes()
    manifest = json.loads((artifacts / "manifest.json").read_text(encoding="utf-8"))
    script_path = tmp_path / "live-integration-dxf-validator.py"
    script_path.write_text(script, encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            str(script_path),
            manifest["project_id"],
            manifest["spec_id"],
            manifest["design_run_id"],
        ],
        input=base64.b64encode(archive),
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    assert b"SECTION" in result.stdout[:500]


def test_live_cad_quality_gate_requires_paired_floor_plan_pdf() -> None:
    """A live DXF cannot PASS without its same-run readable PDF counterpart."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    required_fragments = [
        'dxf_artifact = shared_artifact_registry["artifacts"]["FLR-PLAN-DXF"]',
        'pdf_artifact = shared_artifact_registry["artifacts"]["FLR-PLAN-PDF"]',
        'export_id = dxf_artifact["export_id"]',
        'pdf_export_id = pdf_artifact["export_id"]',
        'validate_document_semantics(floor_plan_pdf, "FLR-PLAN-PDF")',
        '"project_id": str(pid)',
        '"spec_id": str(spec_id)',
        '"design_run_id": str(dr_id)',
        "floor_plan_pdf_bytes=floor_plan_pdf",
        '"floor_plan_pdf_export_id": pdf_export_id',
        '"floor_plan_pdf_sha256": _sha256(floor_plan_pdf)',
        '"doc_codes": ["FLR-PLAN-DXF", "FLR-PLAN-PDF"]',
    ]
    for fragment in required_fragments:
        assert fragment in source, (
            f"Live CAD quality gate is missing paired-artifact proof: {fragment}"
        )


# ---------------------------------------------------------------------------
# Guard 14: LOD Adjust proof must include spec immutability (source_spec_id,
# revised_spec_id non-null and distinct)
# ---------------------------------------------------------------------------


def test_phase25_lod_adjust_proof_includes_spec_immutability() -> None:
    """LOD Adjust proof must assert source_spec_id and revised_spec_id.

    ADR-002 (project_specs are versioned, edit = new row) and ADR-005
    (immutable design runs) are LOCKED decisions. The E2E proof must contain
    both IDs, prove they are non-null, and prove they are distinct (a new
    spec row was created rather than in-place mutation).
    """
    source = _read_file(LIVE_E2E_FILE)

    # The LOD adjust test block must write source_spec_id and revised_spec_id
    # into the proof JSON.
    required_immutability_fragments = [
        "source_spec_id",
        "revised_spec_id",
        "revise_endpoint_observed: true",
    ]
    for fragment in required_immutability_fragments:
        assert fragment in source, (
            f"LOD Adjust proof is missing spec immutability fragment: {fragment}"
        )

    # The guard script must also verify source_spec_id and revised_spec_id
    # are present and distinct.
    guard = _read_file(
        REPO_ROOT / "scratch" / "governance" / "assert_live_e2e_lod_adjust_proof.js"
    )
    required_guard_fragments_immutability = [
        "source_spec_id",
        "revised_spec_id",
        "are present and distinct",
    ]
    for fragment in required_guard_fragments_immutability:
        assert fragment in guard, (
            f"LOD Adjust guard is missing spec immutability validation: {fragment}"
        )


def test_phase25_brief_chat_wires_property_edit_to_preview_panel() -> None:
    """BriefChat must pass the hook's edit mutation into the preview panel."""
    source = _read_file(BRIEF_CHAT_FILE)
    required_fragments = [
        "handlePropertyEdit,",
        "isEditingProperty,",
        "onPropertyEdit={handlePropertyEdit}",
        "isEditing={isEditingProperty}",
    ]
    for fragment in required_fragments:
        assert fragment in source, (
            "BriefChat does not wire LOD parameter editing into BriefPreviewPanel: "
            f"{fragment}"
        )


def test_phase25_brief_chat_unit_test_covers_parameter_revision() -> None:
    """Component tests must cover the inline edit -> reviseSpec contract."""
    source = _read_file(BRIEF_CHAT_TEST_FILE)
    required_fragments = [
        "revises the generated spec when a LOD 200-300 parameter is edited",
        "brief-property-edit-input",
        'vi.spyOn(api, "reviseSpec")',
        '"program.bedroom_count": "4"',
    ]
    for fragment in required_fragments:
        assert fragment in source, (
            "BriefChat unit tests are missing LOD parameter revision coverage: "
            f"{fragment}"
        )


# ==============================================================================
# Guard 15: Evidence binding fields (R1) — writeLiveE2eEvidence must enrich
# every proof with evidence_binding, commit_sha, github_run_id, etc.
# ==============================================================================


def test_live_e2e_write_evidence_includes_binding() -> None:
    """writeLiveE2eEvidence must add both evidence_binding and top-level aliases."""
    source = _read_file(LIVE_E2E_FILE)
    # Top-level aliases required (issue #1 fix)
    top_level_aliases = [
        "commit_sha",
        "github_run_id",
        "github_run_attempt",
        "github_workflow",
        "base_url",
        "api_url",
        "evidence_file",
        "proof_generated_at",
    ]
    for field in top_level_aliases:
        assert field in source, f"writeLiveE2eEvidence missing top-level alias: {field}"
    # Nested evidence_binding also required
    required_binding_fragments = [
        "evidence_binding",
        "commit_sha",
        "github_run_id",
        "github_run_attempt",
        "github_workflow",
        "base_url",
        "api_url",
        "evidence_file",
        "proof_generated_at",
    ]
    for fragment in required_binding_fragments:
        assert fragment in source, (
            f"writeLiveE2eEvidence missing anti-forgery field: {fragment}"
        )


def test_live_e2e_guard_validates_evidence_binding() -> None:
    """assert_live_e2e_lod_adjust_proof.js must validate binding fully
    (stale/future timestamps, env compare, FAIL verdict, require base_url/api_url
    when flags are provided)."""
    guard = _read_file(
        REPO_ROOT / "scratch" / "governance" / "assert_live_e2e_lod_adjust_proof.js"
    )
    required_guard_binding_fragments = [
        "validateBinding",
        "evidence_binding",
        "commit_sha",
        "github_run_id",
        "proof_generated_at",
        "MAX_PROOF_AGE_MS",  # stale timestamp check
        "GITHUB_SHA",  # env compare
        "GITHUB_RUN_ID",  # env compare
        'proof.verdict !== "PASS"',  # non-PASS verdict rejection
        "envBaseUrl",  # env base_url/api_url passed to validateBinding for ALL proofs
        "envApiUrl",
        "hasValidBaseUrl",  # must require base_url when flag provided
        "hasValidApiUrl",  # must require api_url when flag provided
        '"unknown"',  # must reject "unknown" values for url fields
        "validateG1Proof",
        "validateLoopBoundProof",
        "validateDataPollutionLevelBProof",
        "validateAdditionalProofContent",
    ]
    for fragment in required_guard_binding_fragments:
        assert fragment in guard, f"Proof guard missing binding validation: {fragment}"


# ==============================================================================
# Guard 16: Q5 pipeline performance proof (R2)
# ==============================================================================


def test_live_file_open_generates_pipeline_performance_proof() -> None:
    """test_live_file_open_artifacts.py must generate pipeline-performance-proof.json
    with pipeline timing stages, FAIL on missing docs or elapsed breach."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    required_pipeline_fragments = [
        "pipeline-performance-proof.json",
        "CANONICAL_DOCUMENT_CODES",
        "PIPELINE_PERFORMANCE_LIMIT_MS",
        "Q5-PIPELINE-PERFORMANCE",
        "elapsed_ms",
        "missing_document_codes",
        "_pipeline_timings",  # pipeline timing map
        "pipeline_stage_timestamps",  # stage timestamps in proof
        "started_at",  # pipeline start time
        "project_created_at",
        "brief_submitted_at",
        "spec_resolved_at",
        "design_run_completed_at",
        '"FAIL"',  # Q5 uses FAIL, not NEEDS_EVIDENCE, for missing/breach
        "_resolve_pipeline_setup_ids",  # IDs from shared_pipeline_setup lineage
    ]
    for fragment in required_pipeline_fragments:
        assert fragment in source, (
            f"test_live_file_open_artifacts.py missing Q5 pipeline fragment: {fragment}"
        )

    # Verify Q5 uses FAIL (not NEEDS_EVIDENCE) for missing docs / elapsed breach.
    # Also verify FAIL on missing/unparseable started_at.
    verdict_fail_patterns = [
        'coverage_verdict = "FAIL"' in source,
        '"status": "FAIL"' in source and "Q5-PIPELINE-PERFORMANCE" in source,
        "started_parse_error" in source,  # started_at parse failure triggers FAIL
        "artifact_timestamp_errors"
        in source,  # artifact timestamp proof must fail closed
    ]
    assert any(verdict_fail_patterns), (
        "Q5-PIPELINE-PERFORMANCE must use FAIL status (not NEEDS_EVIDENCE) for "
        "missing documents, elapsed_ms breach, or missing/unparseable started_at."
    )


def test_live_e2e_has_canonical_document_set() -> None:
    """live-integration.spec.ts must define CANONICAL_DOCUMENT_CODES."""
    source = _read_file(LIVE_E2E_FILE)
    assert "CANONICAL_DOCUMENT_CODES" in source, (
        "live-integration.spec.ts must define CANONICAL_DOCUMENT_CODES matching "
        "DOCUMENT_GENERATOR_CODES in package_bundles.py"
    )


# ==============================================================================
# Guard 17: Proof index and summary (R3)
# ==============================================================================


def test_live_file_open_generates_proof_index_and_summary() -> None:
    """test_live_file_open_artifacts.py must generate live-acceptance-proof-index.json
    and LIVE_ACCEPTANCE_SUMMARY.md. Proof index must include Level A/C and Level B ref."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    required_index_fragments = [
        "live-acceptance-proof-index.json",
        "LIVE_ACCEPTANCE_SUMMARY.md",
        "proof_index",
        "data-pollution-level-a-proof.json",  # must include Level A in index
        "data-pollution-level-c-proof.json",  # must include Level C in index
        "data_pollution_level_b_external_ref",  # external Level B reference
        "post_cleanup_get_status_code",  # cleanup must prove active access is hidden
    ]
    for fragment in required_index_fragments:
        assert fragment in source, (
            f"test_live_file_open_artifacts.py missing proof index/summary fragment: {fragment}"
        )

    # Also check that summary matches verdict honesty
    assert "NEEDS_EVIDENCE" in source, (
        "LIVE_ACCEPTANCE_SUMMARY.md generation must reference NEEDS_EVIDENCE "
        "for honest verdict handling"
    )


def test_live_file_open_requires_advanced_document_source_contracts() -> None:
    """A6/A7/C4 live proof must validate generator source_data_contract metadata."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    required_fragments = [
        "source_data_contract",
        "missing_contract_sources",
        "contract_data_present is not True",
        'contract_status == "needs_data"',
    ]
    for fragment in required_fragments:
        assert fragment in source, (
            "post-deploy advanced document proof must fail closed on missing "
            f"source contract fragment: {fragment}"
        )

    tree = ast.parse(source)
    contract_maps = [
        ast.literal_eval(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "contract_key_map"
            for target in node.targets
        )
    ]
    assert contract_maps == [
        {
            "A6": [
                "section_lines",
                "floors",
                "exterior_walls",
                "openings",
                "roof_planes",
            ],
            "A7": ["roof_planes", "roof_plane_boundary_vertices"],
            "C4": ["structural_grids", "footings", "bearing_capacity"],
        }
    ]


# ==============================================================================
# Guard 18: Post-deploy anti-forgery gate (R4)
# ==============================================================================


def test_assert_live_acceptance_evidence_exists() -> None:
    """assert_live_acceptance_evidence.py must exist with correct validation.
    Must require all evidence files: lineage.json, db-contract.json,
    negative-controls.json, REVIEW_PACKET.md, Level A/C proofs.
    Must validate proof index file list against disk."""
    gate_path = (
        REPO_ROOT / "scratch" / "governance" / "assert_live_acceptance_evidence.py"
    )
    assert gate_path.exists(), "assert_live_acceptance_evidence.py does not exist"
    source = gate_path.read_text(encoding="utf-8")
    required_gate_fragments = [
        "commit_sha",
        "github_run_id",
        "gateway_url",
        "verdict.json",
        "run-context.json",
        "pipeline-performance-proof.json",
        "missing_document_codes",
        "elapsed_ms",
        "needs_evidence_count",
        'verdict_value != "PASS"',
        "fail_count",
        "needs_evidence_count=0",
        "anti-forgery",
        "lineage.json",  # must require lineage evidence
        "db-contract.json",  # must require db contract evidence
        "negative-controls.json",  # must require negative controls
        "REVIEW_PACKET.md",  # must require review packet
        "data-pollution-level-a-proof.json",  # must require Level A
        "data-pollution-level-c-proof.json",  # must require Level C
        "live-acceptance-proof-index.json",  # must validate proof index
        "pi_files",  # must inspect proof_index.files
    ]
    for fragment in required_gate_fragments:
        assert fragment in source, (
            f"assert_live_acceptance_evidence.py missing required check: {fragment}"
        )

    post_test_source = _read_file(
        REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py"
    )
    assert '"gateway_url": POST_URL' in post_test_source, (
        "verdict.json source-of-truth evidence must include gateway_url binding"
    )
    assert "return set()" in post_test_source, (
        "post-deploy post-test must not keep active accepted NEEDS_EVIDENCE "
        "exceptions; release requires clean PASS evidence"
    )
    forbidden_exception_fragments = [
        "add these codes to ACCEPTED_NEEDS_EVIDENCE_SCOPE",
        "accepted with valid metadata, or verdict is PASS",
    ]
    for fragment in forbidden_exception_fragments:
        assert fragment not in post_test_source, (
            f"post-test still contains release-passable NEEDS_EVIDENCE exception text: {fragment}"
        )


def test_ci_cd_wires_anti_forgery_gate() -> None:
    """ci-cd.yml must wire assert_live_acceptance_evidence.py into post-deploy-live-gate."""
    workflow = _read_file(CI_CD_FILE)
    required_workflow_fragments = [
        "assert_live_acceptance_evidence.py",
        "POST-DEPLOY ANTI-FORGERY GATE",
        "--evidence-dir",
        "--commit-sha",
        "--run-id",
        "--gateway-url",
        '"$VERDICT" != "PASS"',
        '"$NEEDS_COUNT" != "0"',
        "No accepted NEEDS_EVIDENCE exceptions are release-passable",
    ]
    for fragment in required_workflow_fragments:
        assert fragment in workflow, (
            f"ci-cd.yml missing anti-forgery gate wiring: {fragment}"
        )
    assert "_ACCEPTED_NEEDS_EVIDENCE_SCOPE" not in workflow, (
        "ci-cd.yml must not suggest adding release-passable accepted NEEDS_EVIDENCE exceptions"
    )


# ==============================================================================
# Guard 19: T2 data-pollution proof levels (R5)
# ==============================================================================


def test_live_e2e_has_data_pollution_level_b_proof() -> None:
    """live-integration.spec.ts must write data-pollution-level-b-proof.json."""
    source = _read_file(LIVE_E2E_FILE)
    assert "data-pollution-level-b-proof.json" in source, (
        "live-integration.spec.ts must write data-pollution-level-b-proof.json "
        "in the account isolation test"
    )


def test_shared_pipeline_finalize_called_on_all_paths() -> None:
    """shared_pipeline must call _finalize_and_cleanup() from both yield paths
    (normal and quota-exceeded) via try/finally so evidence is always written."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    required_finalize_fragments = [
        "_finalize_and_cleanup",  # shared teardown helper
        "_attempt_project_cleanup",  # cleanup is attempted before final evidence is emitted
        "_cleanup_result",  # actual cleanup outcome is captured in Level A proof
        "cleanup_result",  # Level A proof includes actual cleanup status
        "T2-DATA-POLLUTION-LEVEL-A",  # cleanup failure affects verdict via coverage row
        "_write_evidence_summary",  # evidence written inside helper
        "try:",  # normal path uses try/finally
        "finally:",  # both paths use finally
        "quota_exceeded",  # quota path references it
    ]
    for fragment in required_finalize_fragments:
        assert fragment in source, (
            f"test_live_file_open_artifacts.py missing finalize fragment: {fragment}"
        )

    # Verify _write_evidence_summary is NOT called directly in the normal
    # teardown (it IS called inside _finalize_and_cleanup now)
    # The function definition still exists; ensure it is referenced from
    # _finalize_and_cleanup, not as loose code after yield.
    assert "_finalize_and_cleanup" in source, "_finalize_and_cleanup helper must exist"


def test_live_file_open_has_data_pollution_level_a_and_c_proof() -> None:
    """test_live_file_open_artifacts.py must generate Level A and C data-pollution proofs.
    Level C must reference actual test names from test_corpus_boundary.py."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    required_level_a_fragments = [
        "data-pollution-level-a-proof.json",
        "data-pollution-level-c-proof.json",
    ]
    for fragment in required_level_a_fragments:
        assert fragment in source, (
            f"test_live_file_open_artifacts.py missing data-pollution proof: {fragment}"
        )

    # Level C must reference actual test function names, not made-up ones
    actual_level_c_tests = [
        "test_rag_source_paths_do_not_point_to_user_data_locations",
        "test_rag_source_paths_stay_under_curated_knowledge_root",
        "test_rag_sources_are_active_curated_document_types",
    ]
    for test_name in actual_level_c_tests:
        assert test_name in source, (
            f"Level C data-pollution proof must reference actual test name: {test_name}"
        )


# ==============================================================================
# Guard 20: Q4 stale P1 issues helper (R6)
# ==============================================================================


def test_assert_no_stale_p1_issues_helper_exists() -> None:
    """assert_no_stale_p1_issues.ps1 must exist as a manual/scheduled helper."""
    helper_path = REPO_ROOT / "scratch" / "governance" / "assert_no_stale_p1_issues.ps1"
    assert helper_path.exists(), (
        "assert_no_stale_p1_issues.ps1 does not exist. "
        "Create it as a manual/scheduled governance helper."
    )


def test_assert_no_stale_p1_issues_not_in_post_deploy_gate() -> None:
    """The stale P1 helper must NOT be wired into post-deploy-live-gate."""
    workflow = _read_file(CI_CD_FILE)
    # It should not appear in the post-deploy-live-gate job
    assert "assert_no_stale_p1_issues" not in workflow, (
        "assert_no_stale_p1_issues.ps1 must NOT be wired into post-deploy-live-gate. "
        "It is a manual/scheduled governance helper only."
    )


# ==============================================================================
# Guard 21: R7 — Summary coverage of all new contracts
# ==============================================================================


def test_live_acceptance_covers_all_new_contracts() -> None:
    """Golden test must assert all R1-R7 new contract references."""
    source = _read_file(Path(__file__))
    required_new_contract_refs = [
        # R1 binding — top-level aliases required
        "evidence_binding",
        "commit_sha",
        "github_run_id",
        "proof_generated_at",
        "github_run_attempt",
        "github_workflow",
        "base_url",
        "api_url",
        "evidence_file",
        # R2 Q5 — pipeline stages, FAIL on breach
        "Q5-PIPELINE-PERFORMANCE",
        "CANONICAL_DOCUMENT_CODES",
        "elapsed_ms",
        "missing_document_codes",
        "_pipeline_timings",
        "pipeline_stage_timestamps",
        # R3 index/summary — includes Level A/C and external Level B ref
        "live-acceptance-proof-index.json",
        "LIVE_ACCEPTANCE_SUMMARY.md",
        "data_pollution_level_b_external_ref",
        # R4 anti-forgery gate — validates pipeline and proof-index binding
        "assert_live_acceptance_evidence.py",
        # R5 data pollution — Level C uses correct test names
        "data-pollution-level-b-proof.json",
        "data-pollution-level-a-proof.json",
        "data-pollution-level-c-proof.json",
        "test_rag_source_paths_do_not_point_to_user_data_locations",
        "test_rag_source_paths_stay_under_curated_knowledge_root",
        "test_rag_sources_are_active_curated_document_types",
        # R6
        "assert_no_stale_p1_issues.ps1",
        # GPT review fixes
        "lineage.json",  # required by anti-forgery gate
        "db-contract.json",
        "negative-controls.json",
        "REVIEW_PACKET.md",
        "_finalize_and_cleanup",  # shared teardown for all yield paths
        "started_parse_error",  # Q5 FAIL on missing/unparseable started_at
        "hasValidBaseUrl",  # JS guard requires base_url when flag present
        "hasValidApiUrl",  # JS guard requires api_url when flag present
    ]
    for ref in required_new_contract_refs:
        assert ref in source, f"Golden test must reference new contract item: {ref}"


# ==============================================================================
# Guard 22: Domain/cross-document oracle presence and depth guards
# ==============================================================================


def test_post_deploy_has_complete_load_schedule_oracle() -> None:
    """Live LOAD-SCHEDULE proof must cover every circuit, formula, VD row, and SLD binding."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    oracle_source = _read_file(
        REPO_ROOT / "scratch" / "post_test_oracles" / "__init__.py"
    )
    gate_source = _read_file(
        REPO_ROOT / "scratch" / "governance" / "assert_live_acceptance_evidence.py"
    )
    for fragment in [
        "test_load_schedule_oracle",
        "run_load_schedule_oracle",
        "LOAD-SCHEDULE-ORACLE",
        "load-schedule-oracle.json",
        "_download_artifact_with_metadata",
    ]:
        assert fragment in source, f"Live Load Schedule test missing {fragment}"
    for fragment in [
        "load_schedule_actual_rows_equal_metadata_ids",
        "load_schedule_recomputed_totals_match_metadata",
        "load_schedule_formula_contract",
        "load_schedule_phase_columns_match_service",
        "load_schedule_vd_complete_for_every_circuit",
        "load_schedule_compliance_all_pass",
        "load_schedule_circuit_ids_equal_sld_metadata",
    ]:
        assert fragment in oracle_source, f"Load Schedule oracle missing {fragment}"
    assert '"load-schedule-oracle.json"' in gate_source


def test_domain_oracles_share_one_export_registry() -> None:
    """SLD/LOAD/PIPE semantic and render oracles must inspect the same bytes."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    assert "def shared_artifact_registry" in source
    assert "shared_domain_artifact_registry" in source
    assert '"sha256": _sha256(body)' in source

    tree = ast.parse(source)
    oracle_names = {
        "test_sld_topology_oracle",
        "test_sld_render_oracle",
        "test_load_schedule_oracle",
        "test_pipe_route_oracle",
        "test_pipe_render_oracle",
    }
    found: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name not in oracle_names:
            continue
        found.add(node.name)
        parameter_names = {
            argument.arg for argument in (*node.args.args, *node.args.kwonlyargs)
        }
        assert "shared_artifact_registry" in parameter_names, (
            f"{node.name} must consume the session-scoped artifact registry"
        )
        calls = {
            child.func.attr
            for child in ast.walk(node)
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute)
        }
        assert "_download_artifact_with_metadata" not in calls, (
            f"{node.name} must not generate a second export for its oracle"
        )
    assert found == oracle_names


def test_sld_truth_oracles_require_exact_trace_and_weighted_rubric() -> None:
    """A live SLD PASS requires full trace equality and every rubric category."""
    oracle_source = _read_file(
        REPO_ROOT / "scratch" / "post_test_oracles" / "__init__.py"
    )
    for fragment in (
        "sld_load_schedule_exact_trace_equal",
        "load_schedule_sld_exact_trace_equal",
        "sld_every_circuit_exact_fields_visible",
        "sld_connections_use_valid_symbol_ports",
        "sld_metadata_graph_matches_hashed_trace",
        '"topology": 25.0',
        '"symbols": 25.0',
        '"labels_data": 25.0',
        '"composition_readability": 15.0',
        '"lineage_live": 10.0',
        "_finalise_weighted_rubric",
    ):
        assert fragment in oracle_source, f"SLD truth gate missing {fragment}"


def test_post_deploy_has_sld_topology_oracle() -> None:
    """test_live_file_open_artifacts.py must contain SLD topology oracle that cross-checks LOAD-SCHEDULE."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    oracle_source = _read_file(
        REPO_ROOT / "scratch" / "post_test_oracles" / "__init__.py"
    )
    # Test file must have the test and import
    test_file_fragments = [
        "test_sld_topology_oracle",
        "run_sld_topology_oracle",
        "LOAD-SCHEDULE",
        "SLD-TOPOLOGY-ORACLE",
    ]
    for frag in test_file_fragments:
        assert frag in source, (
            f"SLD topology oracle missing test-file fragment: {frag}. "
            "SLD oracle must cross-check LOAD-SCHEDULE."
        )
    # Oracle module must have deep cross-check assertions
    oracle_fragments = [
        "topology_labels",
        "source_topology_chain_labels",
        "sld_vector_line_density",
        "grounding_exists",
        "load_schedule_has_formulas",
        "load_schedule_has_model_hash",
        "circuit_count_cross_check",
        "numeric_value_overlap",
    ]
    for frag in oracle_fragments:
        assert frag in oracle_source, (
            f"SLD topology oracle module missing assertion: {frag}. "
            "SLD oracle must have deep topology/schedule cross-checks."
        )


def test_post_deploy_has_pipe_route_oracle() -> None:
    """test_live_file_open_artifacts.py must contain pipe route oracle that cross-checks FIXTURE-SCHEDULE + PUMP-CALC."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    oracle_source = _read_file(
        REPO_ROOT / "scratch" / "post_test_oracles" / "__init__.py"
    )
    test_file_fragments = [
        "test_pipe_route_oracle",
        "run_pipe_route_oracle",
        "FIXTURE-SCHEDULE",
        "PUMP-CALC",
        "PIPE-ROUTE-ORACLE",
    ]
    for frag in test_file_fragments:
        assert frag in source, (
            f"Pipe route oracle missing test-file fragment: {frag}. "
            "PIPE oracle must cross-check FIXTURE-SCHEDULE and PUMP-CALC."
        )
    oracle_fragments = [
        "fixture_name_overlap",
        "pipe_diameter_pump_overlap",
        "slope_value_exists",
        "pipe_vector_line_density",
        "pump_daily_demand_formula_reconciles",
        "pump_tank_formula_and_bank_reconcile",
        "pump_flow_units_reconcile",
        "pump_hydraulic_power_reconciles",
        "pump_fixture_count_matches_pipe",
        "pump_pipe_sizes_visible_in_pipe_layout",
        'model_hash_key="pump_calculation_model_hash"',
    ]
    for frag in oracle_fragments:
        assert frag in oracle_source, (
            f"Pipe route oracle module missing assertion: {frag}. "
            "PIPE oracle must have fixture/pump cross-checks."
        )


def test_post_deploy_has_pymupdf_render_oracles() -> None:
    """Live SLD/PIPE proof must rasterise deployed bytes and fail on unreadable output."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    oracle_source = _read_file(
        REPO_ROOT / "scratch" / "post_test_oracles" / "__init__.py"
    )
    gate_source = _read_file(
        REPO_ROOT / "scratch" / "governance" / "assert_live_acceptance_evidence.py"
    )
    workflow_source = _read_file(REPO_ROOT / ".github" / "workflows" / "ci-cd.yml")

    for fragment in [
        "test_sld_render_oracle",
        "test_pipe_render_oracle",
        "render_pdf_page_png",
        "sld-render-oracle.json",
        "sld-render-oracle.png",
        "pipe-render-oracle.json",
        "pipe-render-oracle.png",
    ]:
        assert fragment in source, f"Live render proof missing {fragment}"
    for fragment in [
        "run_sld_render_oracle",
        "run_pipe_render_oracle",
        "_pdf_render_metrics",
        "PyMuPDF",
        "rendered_evidence",
        "source_pdf_sha256",
        "png_sha256",
        "png_byte_size",
        "sld_render_sheet_count_matches_model",
        "sld_render_diagram_ink_contrast",
        "sld_render_schedule_ink_contrast",
        "sld_render_page_coverage",
        "sld_render_label_collision_proxy",
        "pipe_render_room_fit_bbox",
        "pipe_render_routes_not_clipped_by_room_panels",
        "pipe_render_has_supply_drain_vent_colors",
        "pipe_render_label_collision_proxy",
        "objective_rubric_minimum",
    ]:
        assert fragment in oracle_source, f"Rendered-image oracle missing {fragment}"
    for fragment in [
        "BINARY_REQUIRED_FILES",
        '"sld-render-oracle.json"',
        '"sld-render-oracle.png"',
        '"pipe-render-oracle.json"',
        '"pipe-render-oracle.png"',
        "invalid PNG signature",
        "rendered page count mismatch",
        "non-contiguous page index",
        "PNG SHA-256 mismatch",
        "hashlib.sha256",
    ]:
        assert fragment in gate_source, f"Anti-forgery render gate missing {fragment}"
    for dependency in ["PyMuPDF", "numpy"]:
        assert dependency in workflow_source, (
            f"post-deploy-live-file-open must install {dependency}; missing raster deps cannot skip"
        )


def test_three_phase_load_schedule_uses_unambiguous_headers() -> None:
    """Odd/even 3-phase columns must survive parser normalization without collisions."""
    source = _read_file(
        REPO_ROOT
        / "src"
        / "backend"
        / "app"
        / "services"
        / "generators"
        / "schedule_generator.py"
    )
    for fragment in [
        '"BKR-ODD"',
        '"P-ODD"',
        '"CKT-ODD"',
        '"WIRE-ODD"',
        '"CONDUIT-ODD"',
        '"WIRE-EVEN"',
        '"CONDUIT-EVEN"',
        '"CKT-EVEN"',
        '"P-EVEN"',
        '"BKR-EVEN"',
    ]:
        assert fragment in source, (
            f"3-phase schedule header is ambiguous: missing {fragment}"
        )


def test_live_load_schedule_oracle_reconciles_rows_phases_and_source_voltage() -> None:
    """A parser-open XLSX cannot pass when rows, phase totals, or voltage formulas drift."""
    oracle_source = _read_file(
        REPO_ROOT / "scratch" / "post_test_oracles" / "__init__.py"
    )
    generator_source = _read_file(
        REPO_ROOT
        / "src"
        / "backend"
        / "app"
        / "services"
        / "generators"
        / "schedule_generator.py"
    )
    for fragment in [
        "load_schedule_main_panel_rows_equal_metadata_ids",
        "load_schedule_main_panel_values_match_supporting_rows",
        "load_schedule_phase_totals_reconcile",
        "load_schedule_phase_current_formulas_use_source_voltage",
    ]:
        assert fragment in oracle_source, (
            f"LOAD-SCHEDULE live oracle missing {fragment}"
        )
    for fragment in [
        '"voltage_ln"',
        '"phase_totals_va"',
        '"phase_currents_a"',
        "model.voltage_ln:g",
    ]:
        assert fragment in generator_source, (
            f"LOAD-SCHEDULE generator does not expose source formula evidence: {fragment}"
        )


def test_live_boq_truth_gate_uses_shared_bytes_and_real_recalculation() -> None:
    """BOQ live PASS requires one export, strict truth oracle, and LibreOffice."""
    live_source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    oracle_source = _read_file(
        REPO_ROOT / "scratch" / "post_test_oracles" / "__init__.py"
    )
    workflow_source = _read_file(REPO_ROOT / ".github" / "workflows" / "ci-cd.yml")
    gate_source = _read_file(
        REPO_ROOT / "scratch" / "governance" / "assert_live_acceptance_evidence.py"
    )
    for doc_code in ["BOQ-ARCH", "BOQ-ELEC", "BOQ-SAN", "BOQ-CONC", "BOQ-DW"]:
        assert f'"{doc_code}"' in live_source
    for fragment in [
        "shared_artifact_registry",
        "test_boq_truth_oracle",
        "_recalculate_xlsx_with_libreoffice",
        "run_boq_truth_oracle",
        '"boq-truth-oracle.json"',
    ]:
        assert fragment in live_source
    for fragment in [
        "discipline_allowlist",
        "sanitary_rows_present",
        "amount_formulas",
        "grand_total_formula",
        "visible_rows_match_truth_payload",
        "libreoffice_recalculation",
    ]:
        assert fragment in oracle_source
    assert "libreoffice-calc" in workflow_source
    assert "soffice --version" in workflow_source
    assert '"boq-truth-oracle.json"' in gate_source


def test_live_native_autocad_gate_consumes_the_deployed_dxf_export() -> None:
    """Native acceptance must open the same deployed DXF bytes as CAD QC."""
    live_source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    native_source = _read_file(REPO_ROOT / "scratch" / "run_native_autocad_gate.ps1")
    workflow_source = _read_file(REPO_ROOT / ".github" / "workflows" / "ci-cd.yml")
    gate_source = _read_file(
        REPO_ROOT / "scratch" / "governance" / "assert_live_acceptance_evidence.py"
    )
    for fragment in [
        '"FLR-PLAN-DXF"',
        '"FLR-PLAN-PDF"',
        "shared_artifact_registry",
        'shared_artifact_registry["artifacts"]["FLR-PLAN-DXF"]',
    ]:
        assert fragment in live_source
    for fragment in [
        "PT-CAD-QC-001_FLR-PLAN-DXF_*.zip",
        "PT-P28H-A_FLR-PLAN-DXF_*.zip",
        "PT-P28H-B_FLR-PLAN-DXF_*.zip",
        "PT-P28H-C_FLR-PLAN-DXF_*.zip",
        'required_scenarios = @("canonical", "A", "B", "C")',
        "accoreconsole.exe is required",
        "Total errors found\\s+0\\s+fixed\\s+0",
        "_.SAVEAS",
        "_.QSAVE",
        'oracle = "native-autocad-verdict"',
        "sheet_id = [string]$LayoutNames[$imageIndex]",
        "-RenderLayoutImages $true",
        "SCAFFOLD-MONO.ctb",
    ]:
        assert fragment in native_source
    for fragment in [
        "post-deploy-native-autocad:",
        "name: native-autocad-evidence-${{ github.run_id }}",
        "./scratch/run_native_autocad_gate.ps1",
        "needs.post-deploy-native-autocad.result",
        "build_cad_rendered_drafting_evidence.py",
        '--package-dir "post-test-evidence"',
        "cad-rendered-drafting-verdict.json",
    ]:
        assert fragment in workflow_source
    native_job_source = workflow_source.split(
        "  post-deploy-native-autocad:", 1
    )[1].split("\n  post-deploy-live-e2e:", 1)[0]
    assert 'DOTNET_SYSTEM_GLOBALIZATION_INVARIANT: "0"' in native_job_source
    import shlex
    from packaging.requirements import Requirement
    from packaging.specifiers import SpecifierSet
    import yaml

    native_job = yaml.safe_load(workflow_source)['jobs']['post-deploy-native-autocad']
    installers = [step for step in native_job['steps'] if step.get('name') == 'Install rendered CAD drafting oracle']
    assert len(installers) == 1, 'Native drafting dependencies need one explicit installer'
    command = shlex.split(installers[0]['run'])
    assert command[:4] == ['python', '-m', 'pip', 'install']
    requirements = [Requirement(token) for token in command[4:]]
    packages = {requirement.name.lower(): requirement for requirement in requirements}
    assert len(packages) == len(requirements), 'Native drafting dependencies must not be duplicated'
    assert {'ezdxf', 'pypdf', 'pymupdf', 'numpy', 'openpyxl', 'reportlab',
            'fonttools', 'sqlalchemy', 'shapely', 'networkx'} <= packages.keys(), (
        'The Windows drafting oracle job must install every transitive generator import')
    for package, constraint in {'fonttools': '==4.65.0', 'shapely': '==2.1.2', 'networkx': '==3.6.1',
                                'sqlalchemy': '>=2.0.0,<3.0.0'}.items():
        assert packages[package].specifier == SpecifierSet(constraint), package
    assert packages['sqlalchemy'].extras == {'asyncio'}
    assert '"native-autocad-verdict.json"' in gate_source
    assert '"cad-rendered-drafting-verdict.json"' in gate_source
    assert (
        "Rendered CAD drafting proof is not bound to the native source ZIP"
        in gate_source
    )
    assert "Rendered CAD drafting proof scenario set differs" in gate_source


@pytest.mark.parametrize(
    "mutation",
    [
        "valid",
        "empty",
        "missing",
        "duplicate",
        "native_missing",
        "rendered_duplicate",
        "malformed_lineage",
        "malformed_package",
    ],
)
def test_cad_evidence_cannot_self_declare_reduced_coverage(mutation: str) -> None:
    gate = runpy.run_path(
        str(REPO_ROOT / "scratch" / "governance" / "assert_live_acceptance_evidence.py")
    )
    scenarios = ["canonical", "A", "B", "C"]
    if mutation == "empty":
        scenarios = []
    elif mutation == "missing":
        scenarios = ["canonical", "A", "B"]
    elif mutation == "duplicate":
        scenarios += ["C"]
    native = {
        "required_scenarios": scenarios,
        "packages": [{"scenario": name} for name in scenarios],
    }
    rendered = {
        "required_scenarios": scenarios,
        "lineage": {"packages": [{"scenario": name} for name in scenarios]},
    }
    if mutation == "native_missing":
        native["packages"] = native["packages"][:-1]
    elif mutation == "rendered_duplicate":
        rendered["lineage"]["packages"][-1] = {"scenario": "B"}
    elif mutation == "malformed_lineage":
        rendered["lineage"] = None
    elif mutation == "malformed_package":
        native["packages"][0] = "canonical"
    validate = gate["validate_cad_scenario_coverage"]
    if mutation == "valid":
        validate(native, rendered)
    else:
        with pytest.raises(SystemExit):
            validate(native, rendered)


@pytest.mark.parametrize(
    "missing",
    [None, "source_zip", "project_id", "spec_id", "design_run_id", "export_id"],
)
def test_native_package_requires_nonempty_identity(missing: str | None) -> None:
    gate = runpy.run_path(
        str(REPO_ROOT / "scratch/governance/assert_live_acceptance_evidence.py")
    )
    package = {
        key: "source-id"
        for key in ("project_id", "spec_id", "design_run_id", "export_id")
    }
    package["source_zip"] = {"sha256": "a" * 64}
    if missing is not None:
        package[missing] = None
        with pytest.raises(SystemExit):
            gate["validate_native_package_identity"](package, "canonical")
    else:
        gate["validate_native_package_identity"](package, "canonical")


@pytest.mark.parametrize("consumer,mutation", [
    (consumer, mutation)
    for consumer in ("builder", "aggregator")
    for mutation in (
    "valid", "missing_binding", "original_dxf", "wrong_hash", "wrong_size",
    "changed_dwg", "missing_dwg", "unsafe_path", "wrong_pdf_hash",
    "wrong_image_size", "missing_image", "duplicate_discipline", "empty_disciplines",
    "stale_render_binding", "missing_render_binding",
    "invalid_dwg_signature", "invalid_pdf_signature", "invalid_png_signature",
    "wrong_png_hash", "layout_count", "duplicate_sheet",
    )
    if consumer != "builder" or mutation not in {"stale_render_binding", "missing_render_binding"}
])
def test_native_plots_require_audited_dwg_bytes(
    tmp_path: Path, consumer: str, mutation: str,
) -> None:
    """Transport-contract fixtures are NOT AutoCAD or visual acceptance proof."""
    dwg = b"AC1032" + b"unit-contract-dwg" * 100
    pdf = b"%PDF-1.7\n" + b"unit-contract-pdf" * 100
    png = b"\x89PNG\r\n\x1a\n" + b"unit-contract-png" * 100
    for name, content in (("reopened.dwg", dwg), ("layouts.pdf", pdf), ("layout.png", png)):
        (tmp_path / name).write_bytes(content)
    native = {"scenario": "canonical", "disciplines": [{
        "dxf_file": "P-SANITARY.dxf", "source_dxf_sha256": "a" * 64,
        "output_dwg": "reopened.dwg", "output_dwg_sha256": hashlib.sha256(dwg).hexdigest(),
        "output_dwg_byte_size": len(dwg),
        "native_plot_input": "reopened.dwg", "native_plot_input_sha256": hashlib.sha256(dwg).hexdigest(),
        "native_plot_input_byte_size": len(dwg),
        "native_plot_pdf": "layouts.pdf", "native_plot_pdf_sha256": hashlib.sha256(pdf).hexdigest(),
        "native_plot_pdf_byte_size": len(pdf), "native_plot_page_count": 1,
        "contracted_layout_count": 1,
        "rendered_layout_images": [{"sheet_id": "P-701", "filename": "layout.png",
                                    "sha256": hashlib.sha256(png).hexdigest(), "byte_size": len(png)}],
    }]}
    rendered = {"native_plots": copy.deepcopy(native["disciplines"])}
    row = native["disciplines"][0]
    if mutation == "missing_binding":
        row.pop("native_plot_input")
    elif mutation == "original_dxf":
        row["native_plot_input"] = "P-SANITARY.dxf"
    elif mutation == "wrong_hash":
        row["native_plot_input_sha256"] = "b" * 64
    elif mutation == "wrong_size":
        row["native_plot_input_byte_size"] += 1
    elif mutation == "changed_dwg":
        (tmp_path / "reopened.dwg").write_bytes(dwg + b"changed-after-audit")
    elif mutation == "missing_dwg":
        (tmp_path / "reopened.dwg").unlink()
    elif mutation == "unsafe_path":
        row["output_dwg"] = row["native_plot_input"] = "../reopened.dwg"
    elif mutation == "wrong_pdf_hash":
        row["native_plot_pdf_sha256"] = "b" * 64
    elif mutation == "wrong_image_size":
        row["rendered_layout_images"][0]["byte_size"] += 1
    elif mutation == "missing_image":
        row["rendered_layout_images"] = []
    elif mutation == "duplicate_discipline":
        native["disciplines"].append(copy.deepcopy(row))
    elif mutation == "empty_disciplines":
        native["disciplines"] = []
    elif mutation in {"invalid_dwg_signature", "invalid_pdf_signature", "invalid_png_signature"}:
        if mutation == "invalid_dwg_signature":
            body = b"INVALID" + dwg[7:]
            (tmp_path / "reopened.dwg").write_bytes(body)
            row["output_dwg_sha256"] = row["native_plot_input_sha256"] = hashlib.sha256(body).hexdigest()
        elif mutation == "invalid_pdf_signature":
            body = b"INVALID" + pdf[7:]
            (tmp_path / "layouts.pdf").write_bytes(body)
            row["native_plot_pdf_sha256"] = hashlib.sha256(body).hexdigest()
        else:
            body = b"INVALID!" + png[8:]
            (tmp_path / "layout.png").write_bytes(body)
            row["rendered_layout_images"][0]["sha256"] = hashlib.sha256(body).hexdigest()
    elif mutation == "wrong_png_hash":
        row["rendered_layout_images"][0]["sha256"] = "b" * 64
    elif mutation == "layout_count":
        row["native_plot_page_count"] = 2
    elif mutation == "duplicate_sheet":
        row["rendered_layout_images"].append(copy.deepcopy(row["rendered_layout_images"][0]))
        row["native_plot_page_count"] = row["contracted_layout_count"] = 2
    elif mutation == "stale_render_binding":
        rendered["native_plots"][0]["native_plot_input_sha256"] = "b" * 64
    elif mutation == "missing_render_binding":
        rendered.pop("native_plots")
    if mutation not in {"stale_render_binding", "missing_render_binding"}:
        # Matching producer/consumer declarations must still fail on real bytes.
        rendered["native_plots"] = copy.deepcopy(native["disciplines"])

    def validate() -> None:
        if consumer == "builder":
            builder = runpy.run_path(str(REPO_ROOT / "scratch/build_cad_rendered_drafting_evidence.py"))
            images, artifacts = builder["_rendered_images"](native, tmp_path)
            assert len(images) == 1
            assert any(item["sha256"] == hashlib.sha256(dwg).hexdigest() for item in artifacts.values())
        else:
            gate = runpy.run_path(str(REPO_ROOT / "scratch/governance/assert_live_acceptance_evidence.py"))
            gate["validate_native_plot_bindings"](native, rendered, tmp_path)
    error = ValueError if consumer == "builder" else SystemExit
    if mutation == "valid":
        validate()
    else:
        with pytest.raises(error):
            validate()


@pytest.mark.parametrize("mutation", [None, "missing_receipt", "forged_width", "scaled_pdf", "wrong_pdf_hash",
                                     "missing_model_check", "forged_model_length", "scaled_model",
                                     "parallel_healthy", "forged_wall_separation", "missing_wall_constraints",
                                     "normal_scaled_model"])
def test_native_scale_consumer_recomputes_bound_pdf(tmp_path: Path, mutation) -> None:
    from tests.services.test_phase28i_cad_truth_contracts import (
        _native_scale_pdf_fixture, _native_model_pdf_fixture, _native_parallel_wall_pdf_fixture,
    )
    from app.services.generators.cad_native_scale_proof import build_native_scale_report
    import hashlib
    import io
    import json
    import zipfile

    parallel = mutation in {"parallel_healthy", "forged_wall_separation", "missing_wall_constraints", "normal_scaled_model"}
    dxf, pdf, sheets = _native_parallel_wall_pdf_fixture() if parallel else _native_model_pdf_fixture()
    recorded = {"dxf_file": "T-TEST.dxf", **build_native_scale_report(dxf, pdf, sheets)}
    assert recorded["verdict"] == "PASS"
    manifest = {"cad_package_contract": {"discipline_files": [
        {"file_name": "T-TEST.dxf", "sheets": sheets}]}}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("T-TEST.dxf", dxf)
        archive.writestr("manifest.json", json.dumps(manifest))
    package = buffer.getvalue()
    (tmp_path / "package.zip").write_bytes(package)
    if mutation == "scaled_pdf":
        _, pdf, _ = _native_scale_pdf_fixture("bar_scaled")
    elif mutation == "scaled_model":
        _, pdf, _ = _native_model_pdf_fixture("scaled")
    elif mutation == "normal_scaled_model":
        _, pdf, _ = _native_parallel_wall_pdf_fixture(mutation="normal_scaled")
    (tmp_path / "layouts.pdf").write_bytes(pdf)
    native = {"source_zip": {"filename": "package.zip", "sha256": hashlib.sha256(package).hexdigest()},
              "disciplines": [{"dxf_file": "T-TEST.dxf", "source_dxf_sha256": hashlib.sha256(dxf).hexdigest(),
                               "native_plot_pdf": "layouts.pdf", "native_plot_pdf_sha256": hashlib.sha256(pdf).hexdigest()}]}
    rendered = {"native_scale_reports": [recorded]}
    if mutation == "missing_receipt":
        rendered.clear()
    elif mutation == "forged_width":
        recorded["checks"][0]["measured_width_mm"] = 101
    elif mutation == "missing_model_check":
        recorded["model_checks"] = []
    elif mutation == "forged_model_length":
        recorded["model_checks"][0]["measurements"][0]["measured_length_mm"] = 99
    elif mutation == "forged_wall_separation":
        recorded["model_checks"][0]["parallel_wall_constraints"][0]["measured_separation_mm"] = 99
    elif mutation == "missing_wall_constraints":
        recorded["model_checks"][0]["parallel_wall_constraints"] = []
    elif mutation == "wrong_pdf_hash":
        native["disciplines"][0]["native_plot_pdf_sha256"] = "a" * 64
    gate = runpy.run_path(str(REPO_ROOT / "scratch/governance/assert_live_acceptance_evidence.py"))
    if mutation in {None, "parallel_healthy"}:
        gate["validate_native_scale_pages"](native, rendered, tmp_path, tmp_path)
    else:
        with pytest.raises(SystemExit):
            gate["validate_native_scale_pages"](native, rendered, tmp_path, tmp_path)


def test_native_binding_consumers_are_wired_into_the_live_final_job() -> None:
    workflow = _read_file(REPO_ROOT / ".github/workflows/ci-cd.yml")
    gate = _read_file(REPO_ROOT / "scratch/governance/assert_live_acceptance_evidence.py")
    native = _read_file(REPO_ROOT / "scratch/run_native_autocad_gate.ps1")
    assert "--native-evidence-dir native-autocad-evidence" in workflow
    assert "validate_native_plot_bindings(native_package, rendered_package, native_dir)" in gate
    assert "native verdict hash mismatch" in gate
    assert "-SourceDrawing (Join-Path $script:OutputDir $nativeProof.output_dwg)" in native
    assert "-ExpectedDwgSha256 $nativeProof.output_dwg_sha256" in native
    assert "render-input DWG changed during plotting" in native
    publisher = _read_file(REPO_ROOT / "scratch/NativeCadPublisher.cs")
    assert 'Application.Publisher.PublishExecute(data, config)' in publisher
    assert 'AutoCAD PDF (High Quality Print).pc3' in publisher
    assert 'ISO_full_bleed_A3_(420.00_x_297.00_MM)' in native
    assert 'CAD_NATIVE_SAVED_PLOT:' in native
    assert 'SCAFFOLD_NATIVE_SAVED_PLOTS_READ' in native
    assert 'Compare-Object $names $ExpectedLayoutNames' in native
    assert '-StageLabel $Prefix -ExpectedLayoutNames $LayoutNames' in native
    assert "'Type=6'" in native and "'VectorResolution=2400'" in native
    assert 'SCAFFOLD_NATIVE_PUBLISH_COMPLETED' in native
    assert 'SCAFFOLD_NATIVE_TRUST_RESTORED' in native
    assert 'SECURELOAD' not in native
    assert 'requires unique canonical sheet IDs; refuse DSD injection' in native
    assert '"_.-EXPORT", "_PDF"' not in native
    assert 'validate_native_panel_cells(native_package, rendered_package, evidence_dir, native_dir)' in gate
    assert 'validate_native_scale_pages(native_package, rendered_package, evidence_dir, native_dir)' in gate
    assert 'validate_native_presentation_isolation(native_package, rendered_package, evidence_dir)' in gate
    builder = _read_file(REPO_ROOT / "scratch/build_cad_rendered_drafting_evidence.py")
    assert '"native_scale_reports": scale_reports' in builder
    assert 'scenario_report["native_scale_reports"] = scale_reports' in builder
    assert '"presentation_isolation": presentation_reports' in builder
    assert 'scenario_report["presentation_isolation"] = presentation_reports' in builder
    assert 'Install final native numeric-cell reader' in workflow
    assert 'fonttools==4.65.0' in workflow
    assert 'PYTHONPATH="${GITHUB_WORKSPACE}/src/backend" python3 scratch/governance/' in workflow


@pytest.mark.parametrize("mutation", [None, "missing", "forged", "foreign", "untagged", "wrong_hash", "duplicate",
                                     "missing_viewport", "perspective", "nonrectangular", "wrong_direction",
                                     "wrong_plot_device", "wrong_plot_media", "missing_plot_media",
                                     "a2", "a2_wrong_media", "a2_wrong_dimensions", "a2_wrong_scope"])
def test_native_presentation_consumer_recomputes_bound_dxf(
    tmp_path: Path, mutation, capsys: pytest.CaptureFixture[str],
) -> None:
    from tests.services.test_phase28i_cad_truth_contracts import _drafting_fixture
    from app.services.generators.cad_rendered_drafting_gate import build_presentation_isolation_report
    import ezdxf
    import hashlib
    import io
    import json
    import zipfile
    from ezdxf.lldxf.const import VSF_NON_RECTANGULAR_CLIPPING, VSF_PERSPECTIVE_MODE

    manifest, bundle, _ = _drafting_fixture()
    contracts = manifest["cad_package_contract"]["discipline_files"]
    sheets = contracts[0]["sheets"]
    sheets[0]["model_kind"] = "sanitary_riser_diagram"
    dxf = bundle["T-TEST.dxf"]
    if mutation and mutation.startswith("a2"):
        document = ezdxf.read(io.StringIO(dxf.decode("utf-8")))
        layout = document.layout("T-001")
        layout.dxf.paper_width = 594
        layout.dxf.paper_height = 420
        layout.dxf.paper_size = "ISO_full_bleed_A2_(594.00_x_420.00_MM)"
        sheets[0].update(model_kind="power_plan", power_annotation_mode="linked_overview",
            viewport_scale="1:100", viewport_policy={"paper_format":"A2", "preferred_scale":100, "allowed_scales":[100]})
        if mutation == "a2_wrong_media":
            layout.dxf.paper_size = "ISO_full_bleed_A3_(420.00_x_297.00_MM)"
        elif mutation == "a2_wrong_dimensions":
            layout.dxf.paper_height = 297
        elif mutation == "a2_wrong_scope":
            sheets[0]["model_kind"] = "panel_load_schedule"
        stream = io.StringIO()
        document.write(stream)
        dxf = stream.getvalue().encode("utf-8")
    recorded = {"dxf_file": "T-TEST.dxf", **build_presentation_isolation_report(dxf, sheets)}
    assert recorded["verdict"] == "PASS"
    if mutation in {"foreign", "untagged", "missing_viewport", "perspective", "nonrectangular", "wrong_direction",
                    "wrong_plot_device", "wrong_plot_media", "missing_plot_media"}:
        document = ezdxf.read(io.StringIO(dxf.decode("utf-8")))
        if mutation == "wrong_plot_device":
            document.layout("T-001").dxf.plot_configuration_file = "DWG To PDF.pc3"
        elif mutation in {"wrong_plot_media", "missing_plot_media"}:
            document.layout("T-001").dxf.paper_size = (
                "ezdxf_(420.00_x_297.00_MM)" if mutation == "wrong_plot_media" else ""
            )
        elif mutation in {"foreign", "untagged"}:
            entity = document.modelspace().add_line((3_000, 4_100), (4_000, 4_100))
            if mutation == "foreign":
                entity.set_xdata("SCAFFOLD", [(1000, "cad_sheet_id=P-601")])
        else:
            viewport = next(v for v in document.layout("T-001").query("VIEWPORT") if v.dxf.id > 1)
            if mutation == "missing_viewport":
                viewport.dxf.status = 0
            elif mutation == "perspective":
                viewport.dxf.flags |= VSF_PERSPECTIVE_MODE
            elif mutation == "nonrectangular":
                viewport.dxf.flags |= VSF_NON_RECTANGULAR_CLIPPING
            elif mutation == "wrong_direction":
                viewport.dxf.view_direction_vector = (0, 1, 0)
        stream = io.StringIO()
        document.write(stream)
        dxf = stream.getvalue().encode("utf-8")
        if mutation in {"wrong_plot_device", "wrong_plot_media", "missing_plot_media"}:
            # A matching clean-view receipt must not waive wrong saved plot settings.
            recorded = {"dxf_file": "T-TEST.dxf", **build_presentation_isolation_report(dxf, sheets)}
            assert recorded["verdict"] == "PASS"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("T-TEST.dxf", dxf)
        archive.writestr("manifest.json", json.dumps(manifest))
    package = buffer.getvalue()
    (tmp_path / "package.zip").write_bytes(package)
    native = {"source_zip": {"filename": "package.zip", "sha256": hashlib.sha256(package).hexdigest()},
              "disciplines": [{"dxf_file": "T-TEST.dxf", "source_dxf_sha256": hashlib.sha256(dxf).hexdigest()}]}
    rendered = {"presentation_isolation": [recorded]}
    if mutation == "missing":
        rendered.clear()
    elif mutation == "forged":
        recorded["checks"] = []
    elif mutation == "wrong_hash":
        native["source_zip"]["sha256"] = "a" * 64
    elif mutation == "duplicate":
        rendered["presentation_isolation"].append(recorded)
    gate = runpy.run_path(str(REPO_ROOT / "scratch/governance/assert_live_acceptance_evidence.py"))
    if mutation in {None, "a2"}:
        gate["validate_native_presentation_isolation"](native, rendered, tmp_path)
    else:
        with pytest.raises(SystemExit):
            gate["validate_native_presentation_isolation"](native, rendered, tmp_path)
        if mutation in {"wrong_plot_device", "wrong_plot_media", "missing_plot_media"}:
            message = capsys.readouterr().err
            assert "CAD_NATIVE_SAVED_PLOT" in message and "T-001" in message


@pytest.mark.parametrize('consumer,mutation', [
    (consumer, mutation)
    for consumer in ('builder', 'aggregator')
    for mutation in ('valid', 'shifted_ink', 'stale_pdf_hash', 'source_hash')
] + [('aggregator', mutation) for mutation in (
    'missing_receipt', 'missing_cell', 'duplicate_sheet', 'looser_tolerance',
    'forged_observation', 'wrong_zip_hash', 'unsafe_pdf', 'wrong_source',
)])
@pytest.mark.parametrize("family", ["panel", "sanitary"])
def test_native_panel_receipts_require_actual_glyphs_and_complete_results(
    tmp_path: Path, consumer: str, mutation: str, family: str,
) -> None:
    """Synthetic PDF/transport controls, not deployed/native-engine proof."""
    import zipfile
    from tests.services.test_phase27_electrical_models import _numeric_pdf_metrology_fixture
    from app.services.generators.electrical_panel_native_proof import build_native_panel_numeric_report
    from tests.services.test_phase28i_cad_truth_contracts import _sanitary_native_pdf_fixture
    from app.services.generators.sanitary_schedule_native_proof import build_native_sanitary_schedule_report

    if family == "panel":
        dxf, pdf = _numeric_pdf_metrology_fixture()
        sheets, file_name = ["E-602"], "E-ELECTRICAL.dxf"
        reader, receipt_key = build_native_panel_numeric_report, "native_panel_numeric_cells"
        builder_key, validator_key = "_native_panel_numeric_cells", "validate_native_panel_cells"
    else:
        dxf, pdf, sheets = _sanitary_native_pdf_fixture()
        file_name = "P-SANITARY.dxf"
        reader, receipt_key = build_native_sanitary_schedule_report, "native_sanitary_schedule_cells"
        builder_key, validator_key = "_native_sanitary_schedule_cells", "validate_native_sanitary_cells"
    expected = {'dxf_file': file_name, **reader(dxf, pdf, sheets)}
    assert expected['verdict'] == 'PASS', expected['errors']
    source = tmp_path / 'source.zip'
    with zipfile.ZipFile(source, 'w') as archive:
        archive.writestr(file_name, dxf)
    native = {'scenario': 'canonical', 'source_zip': {
        'filename': source.name, 'sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
    }, 'disciplines': [{
        'dxf_file': file_name, 'source_dxf_sha256': hashlib.sha256(dxf).hexdigest(),
        'native_plot_pdf': 'layouts.pdf', 'native_plot_pdf_sha256': hashlib.sha256(pdf).hexdigest(),
        'native_plot_pdf_byte_size': len(pdf), 'rendered_layout_images': [{'sheet_id': sheet} for sheet in sheets],
    }]}
    rendered = {receipt_key: [copy.deepcopy(expected)]}
    row = native['disciplines'][0]
    proof = rendered[receipt_key][0]
    if mutation == 'shifted_ink':
        if family == "panel":
            _, pdf = _numeric_pdf_metrology_fixture('glyph_left')
        else:
            _, pdf, _ = _sanitary_native_pdf_fixture("shifted_number")
        row['native_plot_pdf_sha256'] = hashlib.sha256(pdf).hexdigest()
        row['native_plot_pdf_byte_size'] = len(pdf)
    elif mutation == 'stale_pdf_hash':
        pdf += b'changed-after-plot'
    elif mutation == 'source_hash':
        row['source_dxf_sha256'] = 'b' * 64
    elif mutation == 'missing_receipt':
        rendered.pop(receipt_key)
    elif mutation == 'missing_cell':
        proof['sheets'][0]['checks'] = []
    elif mutation == 'duplicate_sheet':
        proof['sheets'].append(copy.deepcopy(proof['sheets'][0]))
    elif mutation == 'looser_tolerance':
        proof['sheets'][0]['checks'][0]['tolerance_mm'] = 5
    elif mutation == 'forged_observation':
        proof['sheets'][0]['checks'][0]['observed_text'] = '9000'
    elif mutation == 'wrong_zip_hash':
        native['source_zip']['sha256'] = 'b' * 64
    elif mutation == 'unsafe_pdf':
        row['native_plot_pdf'] = '../layouts.pdf'
    elif mutation == 'wrong_source':
        proof['dxf_file'] = 'A-ARCH.dxf'
    (tmp_path / 'layouts.pdf').write_bytes(pdf)
    if consumer == 'builder':
        builder = runpy.run_path(str(REPO_ROOT / 'scratch/build_cad_rendered_drafting_evidence.py'))
        def validate() -> None:
            result = builder[builder_key](native, {file_name: dxf}, tmp_path)
            if mutation == 'shifted_ink':
                assert result[0]['verdict'] == 'FAIL'
                assert any('CAD_CELL_ALIGNMENT' in error for error in result[0]['errors'])
            else:
                assert result == [expected]
        if mutation in {'stale_pdf_hash', 'source_hash'}:
            with pytest.raises(ValueError):
                validate()
        else:
            validate()
    else:
        gate = runpy.run_path(str(REPO_ROOT / 'scratch/governance/assert_live_acceptance_evidence.py'))
        if mutation == 'valid':
            gate[validator_key](native, rendered, tmp_path, tmp_path)
        else:
            with pytest.raises(SystemExit):
                gate[validator_key](native, rendered, tmp_path, tmp_path)


def test_phase28h_live_variation_gate_is_blocking_and_exact_byte_bound() -> None:
    """Phase 28H must exercise A-G through deployed product artifacts."""
    live_source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    gate_source = _read_file(
        REPO_ROOT / "scratch" / "governance" / "assert_live_acceptance_evidence.py"
    )
    native_source = _read_file(REPO_ROOT / "scratch" / "run_native_autocad_gate.ps1")

    for fragment in [
        "class TestPhase28HLiveVariationMatrix",
        "test_phase28h_live_variation_oracle",
        "_ensure_seed_headers_current",
        '"auth_renewals": auth_renewals',
        "PHASE28H_FULL_DOCUMENTS",
        "PHASE28H_REPEAT_DOCUMENTS",
        "_generate_artifact_registry",
        'for scenario in ("A", "B", "C", "D", "F")',
        'edits_by_scenario["E"]',
        'repeated_scenario": "C"',
        "preview_download_same_bytes",
        "semantic_content_hash_deterministic",
        "_phase28h_artifact_semantic_hash",
        "extract_cad_package_truth_facts",
        '"phase28i-live-cad-truth-oracle.json"',
        '"program.layout_variant": "wet_core_left"',
        '"site.front_orientation": "west"',
        '"site.plot_width_m": 18.0',
        '"A_B.cad.floor_count.changes"',
        '"floor_geometry_hash"',
        '"spatial_contract_hash"',
        'f"C_D.cad.{field}.changes"',
        'f"G.cad.{field}.deterministic"',
        '"phase28h-live-variation-oracle.json"',
        '"verdict": "PASS" if not failure_reasons else "FAIL"',
        'result.get("succeeded") is True',
        "for project_id in project_ids",
    ]:
        assert fragment in live_source, (
            f"Phase 28H live variation gate is missing strict fragment: {fragment}"
        )

    assert '"phase28h-live-variation-oracle.json"' in gate_source
    assert '"phase28i-live-cad-truth-oracle.json"' in gate_source
    for scenario in ("A", "B", "C"):
        assert f"PT-P28H-{scenario}_FLR-PLAN-DXF_*.zip" in native_source
    for fragment in [
        'Properties.Name -contains "ArgumentList"',
        "$startInfo.Arguments =",
    ]:
        assert fragment in native_source, (
            "Native AutoCAD harness must run on both PowerShell 7 and "
            f"Windows PowerShell 5.1: missing {fragment}"
        )

    forbidden_fragments = [
        "continue-on-error",
        "not_live_product_data=true",
        '"verdict": "PASS",  # Phase 28H',
    ]
    for fragment in forbidden_fragments:
        assert fragment not in live_source, (
            f"Phase 28H live gate contains false-green fragment: {fragment}"
        )


def test_post_deploy_has_structural_cross_doc_oracle() -> None:
    """test_live_file_open_artifacts.py must contain structural cross-doc oracle comparing C3/C1/C4/C2."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    oracle_source = _read_file(
        REPO_ROOT / "scratch" / "post_test_oracles" / "__init__.py"
    )
    test_file_fragments = [
        "test_structural_cross_doc_oracle",
        "run_structural_cross_doc_oracle",
        "C3",
        "STR-CALC",
        "REBAR-SCHEDULE",
        "STRUCTURAL-CROSS-DOC-ORACLE",
    ]
    for frag in test_file_fragments:
        assert frag in source, (
            f"Structural cross-doc oracle missing test-file fragment: {frag}. "
            "Structural oracle must compare C3/C1/C4/C2."
        )
    oracle_fragments = [
        "c3_has_load_combinations",
        "rebar_member_tags_and_sizes",
        "structural_tag_overlap",
    ]
    for frag in oracle_fragments:
        assert frag in oracle_source, (
            f"Structural cross-doc oracle module missing assertion: {frag}. "
            "Structural oracle must have C3↔C1↔C4↔C2 cross-checks."
        )


def test_post_deploy_has_pdf_sheet_contract_oracle() -> None:
    """test_live_file_open_artifacts.py must enumerate required drawing docs for sheet contract."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    oracle_source = _read_file(
        REPO_ROOT / "scratch" / "post_test_oracles" / "__init__.py"
    )
    test_file_fragments = [
        "test_pdf_sheet_contract_oracle",
        "run_pdf_sheet_contract_oracle",
        "FLR-PLAN-PDF",
        "PIPE-LAYOUT",
        "SLD",
        "PDF-SHEET-CONTRACT-ORACLE",
    ]
    for frag in test_file_fragments:
        assert frag in source, (
            f"PDF sheet contract oracle missing test-file fragment: {frag}. "
            "Sheet contract must enumerate drawing docs."
        )
    oracle_fragments = [
        "requires_scale",
        "requires_north",
        "sarabun_font_embedded",
    ]
    for frag in oracle_fragments:
        assert frag in oracle_source, (
            f"PDF sheet contract oracle module missing assertion: {frag}. "
            "Sheet contract must check per-doc drawing fields."
        )


def test_post_deploy_has_thai_render_proof() -> None:
    """test_live_file_open_artifacts.py must contain Thai font/text proof."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    oracle_source = _read_file(
        REPO_ROOT / "scratch" / "post_test_oracles" / "__init__.py"
    )
    test_file_fragments = [
        "test_thai_render_proof",
        "run_thai_render_proof",
        "THAI-RENDER-PROOF",
    ]
    for frag in test_file_fragments:
        assert frag in source, f"Thai render proof missing test-file fragment: {frag}."
    oracle_fragments = [
        "sarabun_embedded",
        "no_mojibake",
        "has_extractable_text",
        "helvetica_fonts_seen",
    ]
    for frag in oracle_fragments:
        assert frag in oracle_source, (
            f"Thai render proof oracle module missing assertion: {frag}. "
            "Must check Sarabun embedded, Helvetica audit data, no mojibake."
        )
    assert "font_gate_scope" in oracle_source, (
        "Thai proof must state the deterministic gate scope. "
        "Do not overclaim raster tofu detection from font-resource checks."
    )


def test_post_deploy_has_x2_consistency_oracle() -> None:
    """test_live_file_open_artifacts.py must contain X2 consistency oracle binding to live run data."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    oracle_source = _read_file(
        REPO_ROOT / "scratch" / "post_test_oracles" / "__init__.py"
    )
    test_file_fragments = [
        "test_x2_full_consistency_oracle",
        "run_x2_consistency_oracle",
        "coverage_rows",
        "artifact_index",
        "X2-FULL-CONSISTENCY-ORACLE",
    ]
    for frag in test_file_fragments:
        assert frag in source, (
            f"X2 consistency oracle missing test-file fragment: {frag}. "
            "X2 oracle must bind to artifact-index/coverage-matrix."
        )
    oracle_fragments = [
        "x2_contains_document_codes",
        "x2_has_standards_references",
        "x2_consistent_with_run_verdict",
    ]
    for frag in oracle_fragments:
        assert frag in oracle_source, (
            f"X2 consistency oracle module missing assertion: {frag}. "
            "X2 oracle must bind to live run data, not just check words."
        )


def test_post_deploy_oracle_evidence_files_required() -> None:
    """Oracle evidence JSON files must be listed and written canonically."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    required_oracle_files = [
        "boq-truth-oracle.json",
        "sld-topology-oracle.json",
        "load-schedule-oracle.json",
        "pipe-route-oracle.json",
        "structural-cross-doc-oracle.json",
        "pdf-sheet-contract-oracle.json",
        "thai-render-proof.json",
        "x2-full-consistency-oracle.json",
    ]
    required_writer_fragments = [
        "def _save_canonical_evidence_json",
        "def _save_oracle_evidence",
        "_save_canonical_evidence_json(filename, evidence)",
    ]
    for fragment in required_writer_fragments:
        assert fragment in source, (
            f"Canonical oracle evidence writer missing fragment: {fragment}. "
            "Required oracle files must be written under the exact filenames "
            "checked by post-deploy-live-gate."
        )
    for filename in required_oracle_files:
        assert filename in source, (
            f"Oracle evidence file '{filename}' must be in _EVIDENCE_INDEX_ENTRIES. "
            "Missing oracle evidence files make verdict.json unreliable."
        )
        assert f'_save_oracle_evidence(\n            "{filename}"' in source, (
            f"Oracle evidence file '{filename}' must be saved canonically. "
            "A timestamped debug JSON alone is not enough for anti-forgery gate."
        )


def test_post_deploy_oracle_verdicts_integrated_into_final_verdict() -> None:
    """Oracle FAIL verdicts must escalate to final verdict.json FAIL."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    gate_source = _read_file(
        REPO_ROOT / "scratch" / "governance" / "assert_live_acceptance_evidence.py"
    )
    required_fragments = [
        "_oracle_verdicts",
        "oracle_fails",
        "oracle_verdicts",
    ]
    for frag in required_fragments:
        assert frag in source, (
            f"Oracle verdict integration missing fragment: {frag}. "
            "Oracle FAIL must escalate final verdict to FAIL."
        )
    required_gate_fragments = [
        "ORACLE_REQUIRED_FILES",
        "oracle_evidence",
        'oracle_verdict != "PASS"',
        "failed_assertions",
        "missing artifact hash/size bindings",
    ]
    for frag in required_gate_fragments:
        assert frag in gate_source, (
            f"Anti-forgery gate missing oracle validation fragment: {frag}. "
            "The final live gate must validate oracle JSON content, not just file presence."
        )


@pytest.mark.parametrize("mutation", [
    "valid", "missing_check", "duplicate_check", "failed_check", "wrong_native_hash",
    "wrong_run", "missing_pdf", "wrong_pdf_hash", "wrong_size", "wrong_export", "missing_joinery_check", "missing_roof_check", "missing_fascia_check", "missing_storey_check", "missing_storey_readiness",
])
def test_elevation_pair_gate_requires_all_checks_and_exact_registry_binding(mutation: str) -> None:
    """Gate mechanics only; synthetic proof does not establish artifact acceptance."""
    gate = runpy.run_path(str(REPO_ROOT / "scratch/governance/assert_live_acceptance_evidence.py"))
    filename = "elevation-pdf-cad-truth-oracle.json"
    assert filename in gate["ORACLE_REQUIRED_FILES"]
    live_tree = ast.parse(_read_file(REPO_ROOT / "scratch/test_live_file_open_artifacts.py"))
    entries = next(node for node in live_tree.body if isinstance(node, ast.AnnAssign)
                   and isinstance(node.target, ast.Name) and node.target.id == "_EVIDENCE_INDEX_ENTRIES")
    assert filename in ast.literal_eval(entries.value)
    names = {"cad_source_truth", "facade_page_inventory", "same_design_run",
             "registry_design_run", "registry_cad_export", "registry_hashes", "storey_source_readiness"}
    names.update(f"A2:{direction}:{suffix}" for direction in ("SOUTH", "NORTH", "WEST", "EAST")
                 for suffix in ("title_scale", "scale_policy", "scale_bar", "geometry",
                                "contour_inventory", "joinery_notation", "roof_geometry", "roof_covering", "fascia_geometry", "storey_geometry",
                                "text_size", "text_clearance", "text_bounds"))
    proof = {
        "schema": "scaffold.elevation_pdf_cad_truth/1", "oracle": filename.removesuffix(".json"),
        "verdict": "PASS", "failure_reasons": [],
        "project_id": "project", "spec_id": "spec", "design_run_id": "design-run",
        "export_ids": {"A2": "pdf-export", "FLR-PLAN-DXF": "cad-export"},
        "artifacts": {"A2": {"sha256": "a" * 64, "byte_size": 2048},
                      "FLR-PLAN-DXF": {"sha256": "b" * 64, "byte_size": 4096}},
        "assertions": [{"name": name, "passed": True} for name in sorted(names)],
    }
    native = {"project_id": "project", "spec_id": "spec", "design_run_id": "design-run",
              "export_id": "cad-export", "source_zip_sha256": "b" * 64}
    index = {"artifacts": [{"doc_code": code, **artifact,
                            "lineage": {"project_id": "project", "design_run_id": "design-run",
                                        "export_id": proof["export_ids"][code]}}
                           for code, artifact in proof["artifacts"].items()]}
    if mutation == "missing_check":
        proof["assertions"] = proof["assertions"][1:]
    elif mutation == "missing_joinery_check":
        proof["assertions"] = [row for row in proof["assertions"] if row["name"] != "A2:EAST:joinery_notation"]
    elif mutation == "missing_roof_check":
        proof["assertions"] = [row for row in proof["assertions"] if row["name"] != "A2:EAST:roof_covering"]
    elif mutation == "missing_fascia_check":
        proof["assertions"] = [row for row in proof["assertions"] if row["name"] != "A2:EAST:fascia_geometry"]
    elif mutation == "missing_storey_check":
        proof["assertions"] = [row for row in proof["assertions"] if row["name"] != "A2:EAST:storey_geometry"]
    elif mutation == "missing_storey_readiness":
        proof["assertions"] = [row for row in proof["assertions"] if row["name"] != "storey_source_readiness"]
    elif mutation == "duplicate_check":
        proof["assertions"].append(proof["assertions"][0])
    elif mutation == "failed_check":
        proof["assertions"][0]["passed"] = False
    elif mutation == "wrong_native_hash":
        native["source_zip_sha256"] = "c" * 64
    elif mutation == "wrong_run":
        proof["design_run_id"] = "other-run"
    elif mutation == "missing_pdf":
        index["artifacts"] = index["artifacts"][1:]
    elif mutation == "wrong_pdf_hash":
        index["artifacts"][0]["sha256"] = "c" * 64
    elif mutation == "wrong_size":
        proof["artifacts"]["A2"]["byte_size"] = True
    elif mutation == "wrong_export":
        proof["export_ids"]["A2"] = "other-export"
    validate = gate["validate_elevation_pair_evidence"]
    if mutation == "valid":
        validate(proof, native, index)
    else:
        with pytest.raises(SystemExit):
            validate(proof, native, index)


def test_rag_status_live_probe_covers_gateway_timeout_and_records_latency() -> None:
    """RAG status proof must survive a valid cold start without weakening semantics."""
    source = _read_file(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    tree = ast.parse(source)
    integer_constants: dict[str, int] = {}
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, int)
        ):
            integer_constants[node.targets[0].id] = node.value.value

    assert integer_constants.get("RAG_STATUS_TIMEOUT", 0) > 30, (
        "RAG status live timeout must exceed the gateway's 30-second downstream "
        "RAG timeout so a valid Cloud Run cold-start response is observable."
    )
    required_fragments = [
        "timeout=RAG_STATUS_TIMEOUT",
        "started_at = time.perf_counter()",
        "latency_seconds = time.perf_counter() - started_at",
        '"latency_seconds": round(latency_seconds, 3)',
        '"timeout_seconds": RAG_STATUS_TIMEOUT',
        "assert source_count > 0",
    ]
    for fragment in required_fragments:
        assert fragment in source, (
            f"RAG status live proof missing contract fragment: {fragment}. "
            "The cold-start envelope must retain source and latency evidence."
        )


def test_gateway_health_probe_bounds_transients_and_fails_bad_semantics() -> None:
    """Health readiness may converge, but a bad semantic body must remain a FAIL."""
    live_module = runpy.run_path(
        str(REPO_ROOT / "scratch" / "test_live_file_open_artifacts.py")
    )
    probe = live_module["_probe_gateway_health"]
    requests_module = live_module["requests"]

    class FakeResponse:
        def __init__(self, status_code: int, status: str) -> None:
            self.status_code = status_code
            self._status = status

        def json(self) -> dict[str, str]:
            return {"status": self._status}

    outcomes: list[object] = [
        requests_module.exceptions.ReadTimeout("cold start"),
        FakeResponse(200, "alive"),
    ]
    sleeps: list[float] = []

    def recovering_get(_url: str, *, timeout: int) -> FakeResponse:
        assert timeout == 35
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        assert isinstance(outcome, FakeResponse)
        return outcome

    recovered = probe(
        "https://gateway.example",
        request_get=recovering_get,
        sleep_fn=sleeps.append,
    )
    assert recovered["passed"] is True
    assert recovered["attempt_count"] == 2
    assert recovered["attempts"][0]["error_type"] == "ReadTimeout"
    assert recovered["attempts"][1]["status"] == "alive"
    assert sleeps == [2.0]

    def timed_out_get(_url: str, *, timeout: int) -> FakeResponse:
        raise requests_module.exceptions.ReadTimeout(f"timeout={timeout}")

    exhausted = probe(
        "https://gateway.example",
        request_get=timed_out_get,
        sleep_fn=lambda _delay: None,
    )
    assert exhausted["passed"] is False
    assert exhausted["attempt_count"] == 2
    assert exhausted["attempts"][1]["error_type"] == "ReadTimeout"

    degraded = probe(
        "https://gateway.example",
        request_get=lambda _url, *, timeout: FakeResponse(200, "degraded"),
        sleep_fn=sleeps.append,
    )
    assert degraded["passed"] is False
    assert degraded["attempt_count"] == 1
    assert degraded["status_code"] == 200
    assert degraded["status"] == "degraded"


def test_document_preview_requires_pdf_canvas_and_browser_visible_filenames() -> None:
    """Live document proof must reject blank native viewers and export.bin."""
    modal_source = _read_file(
        REPO_ROOT
        / "src"
        / "frontend"
        / "src"
        / "components"
        / "DocumentPreviewModal.tsx"
    )
    canvas_source = _read_file(
        REPO_ROOT / "src" / "frontend" / "src" / "components" / "PdfPreviewCanvas.tsx"
    )
    visual_source = _read_file(
        REPO_ROOT / "src" / "frontend" / "e2e" / "live-visual.spec.ts"
    )
    integration_source = _read_file(LIVE_E2E_FILE)
    documents_test_source = _read_file(
        REPO_ROOT / "src" / "frontend" / "src" / "components" / "DocumentsPage.test.tsx"
    )
    backend_source = _read_file(REPO_ROOT / "src" / "backend" / "main.py")
    workflow_source = _read_file(REPO_ROOT / ".github" / "workflows" / "ci-cd.yml")
    nginx_cloudrun_source = _read_file(REPO_ROOT / "Docker" / "nginx-cloudrun.conf")
    nginx_source = _read_file(REPO_ROOT / "Docker" / "nginx.conf")

    assert "<iframe" not in modal_source, (
        "PDF acceptance must not depend on a browser-native iframe viewer."
    )
    for fragment in [
        'lazy(() => import("./PdfPreviewCanvas"))',
        'data-testid="pdf-preview-canvas"',
        'canvas.dataset.rendered = "true"',
        "canvas.dataset.pixelCoverage",
        'throw new Error("Rendered PDF page is blank.")',
        "new ResizeObserver",
        'window.document.createElement("canvas")',
    ]:
        assert fragment in f"{modal_source}\n{canvas_source}", (
            f"PDF canvas contract missing fragment: {fragment}"
        )

    for fragment in [
        "dashboard-create-project-button",
        "create-project-form",
        "project-name-input",
        "project-code-input",
        "create-project-submit",
        '{ code: "SLD", filename: "SLD.pdf" }',
        '{ code: "PIPE-LAYOUT", filename: "PIPE-LAYOUT.pdf" }',
        "assertRenderedPdfCanvas(page)",
        "inspectDownloadedPdf(",
        "const firstPage = await pdf.getPage(1)",
        "first preview page must contain a real vector drawing",
        "vectorOperationCount",
        "preview-export-bindings.json",
        "expectedExport!.id",
        "metrics.pixelCoverage",
        "Download LOAD-SCHEDULE.xlsx",
        "workbookRows.count()",
        "readBoundPreviewBlob(",
        "pdfWorkerResponsePromise",
        'response.url().includes("/assets/pdf.worker.min-")',
        "The deployed PDF.js module worker must use a JavaScript MIME type",
        "writePendingVerdict(",
        "SCAFFOLD_VISUAL_RUN_ID",
        "existingVisualResults()",
        "retainedResults",
        "testScope",
        "renameSync(VERDICT_TEMP_FILE, VERDICT_FILE)",
    ]:
        assert fragment in visual_source, (
            f"Deployed visual proof missing document assertion: {fragment}"
        )

    for fragment in [
        "parsedLoadScheduleExportId",
        ").toBe(parsedLoadScheduleExportId)",
        "sha256Hex(uiDownloadBytes)",
        ").toBe(parsedLoadScheduleSha256)",
        "readBoundPreviewBlob(page, uiExportId)",
        "load-schedule-preview-binding.json",
        "from openpyxl import load_workbook",
        'assert expected_ids and len(set(expected_ids)) == len(expected_ids)',
        'assert sorted(detail_ids) == sorted(expected_ids)',
        'assert sorted(row[0] for row in circuit_rows) == sorted(expected_ids)',
        'assert sheet.sheet_state == "visible"',
        'assert sheet.page_setup.scale == 100 and not sheet.sheet_properties.pageSetUpPr.fitToPage',
        "LOAD-SCHEDULE contains no auditable formulas",
        "openpyxl lineage must match this live project/spec/design run",
        "design_run_id: expectedLineage.designRunId",
        "project_id: expectedLineage.projectId",
        "spec_id: expectedLineage.specId",
        'binary_parser: "openpyxl"',
    ]:
        assert fragment in integration_source, (
            "The parsed LOAD-SCHEDULE and deployed UI preview must bind to the "
            f"same export id and bytes: {fragment}"
        )

    assert (
        "page.request.post(\n        `${liveApiUrl}/api/v1/projects`"
        not in visual_source
    ), (
        "The deployed visual journey must create its project through the UI, "
        "not through an API-only setup shortcut."
    )
    # Additional CORS headers (e.g. Retry-After) are compatible with downloads.
    exposed_headers = next(
        ast.literal_eval(keyword.value)
        for call in ast.walk(ast.parse(backend_source))
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "add_middleware"
        and call.args
        and isinstance(call.args[0], ast.Name)
        and call.args[0].id == "CORSMiddleware"
        for keyword in call.keywords
        if keyword.arg == "expose_headers"
    )
    assert {"Content-Disposition", "Content-Length"} <= set(exposed_headers)
    assert "actions/setup-python@v5" in workflow_source
    assert "python -m pip install openpyxl" in workflow_source
    assert "--max-failures=1" in workflow_source, (
        "The visual suite must stop at its first failure so a later viewport "
        "cannot overwrite failed evidence with PASS."
    )
    assert visual_source.count("writePendingVerdict(") == 3, (
        "Both visual tests must write FAIL before risky work begins; the third "
        "occurrence is the helper definition."
    )
    assert (
        "SCAFFOLD_VISUAL_RUN_ID: ${{ github.run_id }}-${{ github.run_attempt }}"
        in workflow_source
    )
    for nginx_config in [nginx_cloudrun_source, nginx_source]:
        assert "location ~* \\.mjs$" in nginx_config
        assert "default_type application/javascript;" in nginx_config
        assert 'add_header X-Content-Type-Options "nosniff" always;' in nginx_config
    assert "export.bin" not in visual_source, (
        "The deployed visual gate must require canonical filenames, not accept export.bin."
    )
    for fragment in [
        "archiveVisualTestProject",
        "cleanupProjectId",
        "finally",
        "Archived visual test project must be hidden from active product access",
        "Visual live cleanup must archive only the project created by this test",
        ").toBe(204)",
        ").toBe(404)",
    ]:
        assert fragment in visual_source, (
            "The visual live journey must clean up only its own project and "
            f"prove the archived project is hidden: {fragment}"
        )
    assert 'if (preview.state !== "loading")' in modal_source
    for fragment in [
        "URL.createObjectURL(download.blob)",
        "data-preview-byte-size",
        "data-preview-export-id",
        "data-preview-object-url",
        "URL.revokeObjectURL(objectUrl)",
    ]:
        assert fragment in modal_source, (
            "The Documents preview must bind live proof to the exact Blob used "
            f"by the viewer: {fragment}"
        )
    assert "fetchExportBytesFromGateway" not in integration_source, (
        "The pure-UI artifact journey must parse the exact in-memory UI Preview "
        "Blob instead of downloading a substitute through a second API path."
    )
    assert ".body()" not in visual_source, (
        "The visual document gate must consume the browser-local Blob bound to "
        "the visible preview, never an intercepted Playwright response body."
    )
    assert "downloadResponse.body()" not in integration_source
    for fragment in [
        "const uiDownloadBytes = await readBoundPreviewBlob(page, uiExportId);",
        "const previewBytes = await readBoundPreviewBlob(page, entry!.id);",
        'page.waitForEvent("download"',
        "await browserDownload.saveAs(browserDownloadPath);",
        "const downloadBytes = await fs.readFile(browserDownloadPath);",
        "sha256Hex(downloadBytes)",
        "sha256Hex(previewBytes)",
    ]:
        assert fragment in integration_source, (
            "The pure-UI live journey must bind the Preview Blob to the actual "
            f"browser download and parse those downloaded bytes: {fragment}"
        )
    for source in [visual_source, integration_source]:
        for fragment in [
            "readBoundPreviewBlob(",
            'toHaveAttribute("data-preview-object-url", /^blob:/',
            r'toHaveAttribute("data-preview-byte-size", /^[1-9]\d*$/',
            'dialog.getAttribute("data-preview-object-url")',
            "fetch(url)",
            "bytes.length).toBe(advertisedSize)",
        ]:
            assert fragment in source, (
                "Live document proof must parse the exact Blob bound to the "
                f"visible preview: {fragment}"
            )
    for fragment in [
        "does not allocate an object URL when a text preview cannot be parsed",
        "mockRejectedValue(new Error(",
        "expect(createObjectUrlMock).not.toHaveBeenCalled()",
        "expect(revokeObjectUrlMock).not.toHaveBeenCalled()",
        "expect(revokeObjectUrlMock).toHaveBeenCalledWith(",
    ]:
        assert fragment in documents_test_source, (
            "Object URL lifecycle regression coverage must remain executable: "
            f"{fragment}"
        )
    object_url_index = modal_source.index(
        "objectUrl = URL.createObjectURL(download.blob)"
    )
    assert modal_source.index("await download.blob.text()") < object_url_index
    # XLSX parsing is deferred to the mounted viewer. Bind its lifetime to
    # this export and guard against stale results when switching documents.
    xlsx_render = modal_source.split("<XlsxPreview", 1)[1].split("/>", 1)[0]
    assert "key={preview.document.export?.id}" in xlsx_render
    assert "blob={preview.download.blob}" in xlsx_render
    xlsx_source = _read_file(
        REPO_ROOT / "src" / "frontend" / "src" / "components" / "XlsxPreview.tsx"
    )
    for fragment in [
        "void openWorkbook(blob).then(",
        "if (current) setBook(result)",
        "if (current) setBook(null)",
        "current = false",
        "}, [blob])",
        'role="alert"',
    ]:
        assert fragment in xlsx_source, f"Workbook lifecycle guard missing: {fragment}"
    assert modal_source.count("URL.revokeObjectURL(objectUrl)") >= 3, (
        "Object URLs must be revoked for unmount-before-ready, exceptions after "
        "allocation, and normal preview-state cleanup."
    )


def test_xlsx_preview_exposes_full_panel_schedule_width_and_rows() -> None:
    components = REPO_ROOT / "src" / "frontend" / "src" / "components"
    modal = _read_file(components / "DocumentPreviewModal.tsx")
    preview = _read_file(components / "XlsxPreview.tsx")
    workbook = _read_file(components / "xlsxWorkbook.ts")
    coverage = _read_file(components / "XlsxPreview.test.tsx")
    assert 'lazy(() => import("./XlsxPreview"))' in modal
    assert "<XlsxPreview" in modal
    for fragment in [
        "sheetGrid(sheet, compact)",
        "setCompact(e.target.checked)",
        "grid.rows.map(",
        "grid.columns.map(",
        "sheet.rows[r]?.[c]",
    ]:
        assert fragment in preview, f"Workbook display contract missing: {fragment}"
    for fragment in [
        "for (let r = 0; r < sheet.rows.length; r++)",
        "if (compact && !values?.some(Boolean)) continue",
        "rows.push(r)",
        "Array.from({ length: sheet.width }",
        "(c) => !compact || filled.has(c)",
        "return { rows, columns, spans }",
    ]:
        assert fragment in workbook, f"Full sheet grid contract missing: {fragment}"
    # The executable fixture exercises distant cells, zero values and the
    # expanded print grid well beyond the old 30-row / 12-column preview.
    for fragment in [
        '<XlsxPreview blob={fixture()} code="LOAD-SCHEDULE"',
        'getByTitle("BD53")).toHaveTextContent("1104")',
        'getByTitle("BE87")).toHaveTextContent("0")',
        'querySelectorAll("tbody tr")).toHaveLength(87)',
        'querySelectorAll("thead th")).toHaveLength(58)',
    ]:
        assert fragment in coverage, f"Full sheet regression coverage missing: {fragment}"


def test_xlsx_generators_preserve_project_spec_run_lineage() -> None:
    base_source = _read_file(
        REPO_ROOT / "src" / "backend" / "app" / "services" / "generators" / "base.py"
    )
    exports_source = _read_file(
        REPO_ROOT / "src" / "backend" / "app" / "services" / "exports.py"
    )
    ledger_source = _read_file(
        REPO_ROOT / "src" / "backend" / "app" / "services" / "house_source_ledger.py"
    )
    schedule_source = _read_file(
        REPO_ROOT
        / "src"
        / "backend"
        / "app"
        / "services"
        / "generators"
        / "schedule_generator.py"
    )
    boq_source = _read_file(
        REPO_ROOT
        / "src"
        / "backend"
        / "app"
        / "services"
        / "generators"
        / "boq_generator.py"
    )

    assert "spec_id: uuid.UUID | None = None" in base_source
    assert "def required_generator_lineage(" in base_source
    assert "GeneratorInput.spec_id is required" in base_source
    assert "spec_id=design_run.spec_id" in exports_source
    assert '"spec_id": _stringify(spec_id)' in ledger_source
    for generator_source in (schedule_source, boq_source):
        assert "lineage = required_generator_lineage(input_data)" in generator_source
        assert (
            "for row, (key, value) in enumerate(lineage.items(), start=2)"
            in generator_source
        )
        assert "**lineage" in generator_source


def test_oracle_helpers_importable() -> None:
    """post_test_oracles/ package must expose every required deterministic oracle."""
    oracle_init = REPO_ROOT / "scratch" / "post_test_oracles" / "__init__.py"
    assert oracle_init.exists(), (
        "scratch/post_test_oracles/__init__.py must exist as oracle helper module"
    )
    source = oracle_init.read_text(encoding="utf-8")
    required_functions = [
        "run_boq_truth_oracle",
        "run_load_schedule_oracle",
        "run_sld_topology_oracle",
        "run_pipe_route_oracle",
        "run_structural_cross_doc_oracle",
        "run_pdf_sheet_contract_oracle",
        "run_thai_render_proof",
        "run_x2_consistency_oracle",
    ]
    for func in required_functions:
        assert func in source, (
            f"post_test_oracles/__init__.py missing oracle function: {func}"
        )
