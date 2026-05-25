"""Static guards for live acceptance tests and CI wiring.

These tests intentionally check the tests. They catch the failure mode where
CI/CD reports green because live E2E was silently skipped, mocked, or detached
from the gateway API.
"""

from __future__ import annotations

from pathlib import Path

import pytest


pytestmark = pytest.mark.golden_fast

REPO_ROOT = Path(__file__).resolve().parents[2]


def _read(relative_path: str) -> str:
    return (REPO_ROOT / relative_path).read_text(encoding="utf-8")


def test_cd_runs_live_e2e_in_no_mock_mode() -> None:
    """Post-deploy Playwright must run against frontend and gateway, not skip."""
    workflow = _read(".github/workflows/ci-cd.yml")

    assert "Live E2E test against deployed frontend" in workflow
    assert "PLAYWRIGHT_BASE_URL: ${{ needs.deploy.outputs.frontend_url }}" in workflow
    assert "LIVE_API_URL: ${{ needs.deploy.outputs.gateway_url }}" in workflow
    assert 'SCAFFOLD_LIVE_E2E: "1"' in workflow


def test_live_integration_spec_uses_gateway_api_without_browser_mocks() -> None:
    """Live E2E must use the real gateway API and must not mock browser routes."""
    spec = _read("src/frontend/e2e/live-integration.spec.ts")

    assert "process.env.LIVE_API_URL" in spec
    assert "SCAFFOLD_LIVE_E2E" in spec
    assert "playwrightRequest.newContext" in spec
    assert 'page.goto("/", { waitUntil: "domcontentloaded" })' in spec
    assert "frontend root must serve HTML, not XML bucket listing" in spec
    assert "thaiGoldenBrief" in spec
    assert "expectGoldenBriefMapping(briefBody.mapping)" in spec
    assert "`/api/v1/projects/${projectId}/canvas-data`" in spec
    assert "`/api/v1/projects/${projectId}/schedule`" in spec
    assert "`/api/v1/design-runs/${designRunId}/exports`" in spec
    assert "`/api/v1/exports/${uiExportId}/download`" in spec
    assert "brief-live.png" in spec
    assert "canvas-live.png" in spec
    assert "documents-live.png" in spec
    assert "page.route(" not in spec
    assert "__reactFiber" not in spec
    assert "/api/v1/api/v1" not in spec


def test_live_artifact_smoke_checks_semantic_mapping_and_openable_xlsx() -> None:
    """Artifact smoke must prove mapping values and parse the XLSX package."""
    smoke = _read("scratch/test_live_artifact_smoke.py")

    assert "_assert_golden_brief_mapping(mapping)" in smoke
    assert "_assert_xlsx_package_opens(body)" in smoke
    assert "zipfile.ZipFile" in smoke
    assert "front_orientation" in smoke
    assert "occupant_count" in smoke
    assert "parking_count" in smoke
    assert "pytest.skip" not in smoke


def test_post_deploy_brief_rejects_obvious_response_text_mojibake() -> None:
    """Brief smoke must catch unreadable response text, not only response shape."""
    brief_smoke = _read("scratch/test_post_deploy_brief.py")

    assert "_assert_readable_response_text(response_text)" in brief_smoke
    assert "response_text contains question-mark mojibake" in brief_smoke
