"""Static golden guards for the live acceptance Playwright suite.

These tests do not replace the deployed run. They prevent accidental weakening
of the no-mock live suite required by the File 03 handoff.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = [pytest.mark.current, pytest.mark.golden_fast, pytest.mark.live]

PROJECT_ROOT = Path(__file__).resolve().parents[3]
LIVE_SPEC = PROJECT_ROOT / "frontend" / "e2e" / "live-integration.spec.ts"


def _live_spec_source() -> str:
    assert LIVE_SPEC.exists(), f"Missing live Playwright spec: {LIVE_SPEC}"
    return LIVE_SPEC.read_text(encoding="utf-8")


def test_live_acceptance_suite_has_no_browser_route_mocks() -> None:
    """Live tests must not intercept network calls with Playwright mocks."""

    source = _live_spec_source()
    forbidden_fragments = (
        "page.route(",
        "context.route(",
        "browserContext.route(",
        "route.fulfill(",
    )
    for fragment in forbidden_fragments:
        assert fragment not in source, (
            f"Live acceptance spec must not contain {fragment!r}; "
            "File 03 requires real frontend/backend traffic."
        )


def test_live_acceptance_suite_is_environment_gated() -> None:
    """Live tests must run only when the explicit live gate is enabled."""

    source = _live_spec_source()
    assert 'process.env.SCAFFOLD_LIVE_E2E === "1"' in source
    assert "PLAYWRIGHT_BASE_URL" in source
    assert "LIVE_API_URL" in source
    assert "Set SCAFFOLD_LIVE_E2E=1" in source


def test_live_acceptance_suite_proves_frontend_lineage() -> None:
    """The deployed UI path must prove brief, canvas, and document lineage."""

    source = _live_spec_source()
    required_fragments = (
        "frontend drives brief, canvas, and documents against deployed APIs",
        "brief/projects/${projectId}/turns",
        "expectGoldenBriefMapping",
        "/projects/${projectId}/canvas",
        "canvas-data",
        "/projects/${projectId}/documents",
        "attachScreenshot",
        "brief-live.png",
        "canvas-live.png",
        "documents-live.png",
    )
    for fragment in required_fragments:
        assert fragment in source, (
            f"Live acceptance spec is missing required evidence hook: {fragment}"
        )


def test_live_acceptance_suite_rejects_static_bucket_xml() -> None:
    """The first page proof must verify HTML, not object-storage XML listing."""

    source = _live_spec_source()
    assert "text/html" in source
    assert "ListBucketResult" in source


def test_live_acceptance_suite_has_account_isolation_evidence() -> None:
    """File 03 requires user A/B proof for protected resources.

    The live spec now includes an 'account isolation blocks cross-user access'
    test that registers User B, probes User A's project/canvas/schedule
    endpoints, and expects 404 or 403 responses.
    """

    source = _live_spec_source()
    required_fragments = (
        "isolation",
        "User B",
        "403",
        "404",
    )
    missing = [fragment for fragment in required_fragments if fragment not in source]
    assert not missing, (
        "Live acceptance spec must include account-isolation evidence hooks; "
        f"missing {missing}."
    )
