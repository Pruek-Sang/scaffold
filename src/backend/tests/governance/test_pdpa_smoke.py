"""PDPA framework smoke tests from File 04.

These tests verify the automated compliance scaffold: checklist presence,
current safe endpoints, and future endpoint contracts.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

pytestmark = [pytest.mark.current, pytest.mark.governance]

CHECKLIST_PATH = Path(__file__).with_name("PDPA_CHECKLIST.md")
BACKEND_MAIN_PATH = Path(__file__).resolve().parents[2] / "main.py"
BACKEND_ROOT = BACKEND_MAIN_PATH.parent
REPO_ROOT = BACKEND_ROOT.parents[1]


def _load_cold_gateway_routes() -> set[str]:
    """Return gateway routes from a fresh interpreter.

    This smoke test runs late in the full backend suite, where module cache or
    monkeypatch state from unrelated tests can pollute in-process app imports.
    A subprocess verifies the real gateway cold-start route table without
    weakening the endpoint requirement.
    """
    script = """
import json
from pathlib import Path
from main import create_application

app = create_application()
routes = sorted(getattr(route, "path", "") for route in app.routes)
print(json.dumps(routes))
""".strip()
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        [
            str(BACKEND_ROOT),
            str(REPO_ROOT),
            env.get("PYTHONPATH", ""),
        ]
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=BACKEND_ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return set(json.loads(result.stdout))


def test_pdpa_checklist_exists_with_required_sections() -> None:
    assert CHECKLIST_PATH.exists()
    text = CHECKLIST_PATH.read_text(encoding="utf-8")
    required_sections = (
        "## Scope",
        "## Current Technical Guardrails",
        "## Future Endpoint Coverage",
        "## Future Compliance Tests",
        "## Required Human Governance",
    )
    for section in required_sections:
        assert section in text


def test_authenticated_me_endpoint_exists_in_route_table() -> None:
    routes = _load_cold_gateway_routes()
    assert "/api/v1/me" in routes


@pytest.mark.future(reason="GitHub #46: PDPA data export endpoint is Level 3 work.")
@pytest.mark.skip(reason="GitHub #46: /api/v1/me/data-export is not implemented yet.")
@pytest.mark.asyncio
async def test_user_data_export_endpoint_exists(async_client, auth_headers_fixture) -> None:
    response = await async_client.get(
        "/api/v1/me/data-export",
        headers=auth_headers_fixture,
    )

    assert response.status_code != 404


@pytest.mark.future(reason="GitHub #46: PDPA erasure endpoint is Level 3 work.")
@pytest.mark.skip(reason="GitHub #46: DELETE /api/v1/me is not implemented yet.")
@pytest.mark.asyncio
async def test_user_erasure_endpoint_exists(async_client, auth_headers_fixture) -> None:
    response = await async_client.delete("/api/v1/me", headers=auth_headers_fixture)

    assert response.status_code != 404
