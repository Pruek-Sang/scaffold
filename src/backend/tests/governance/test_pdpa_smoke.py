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


def _load_cold_gateway_route_diagnostics() -> dict[str, object]:
    """Return gateway route and endpoint diagnostics from a fresh interpreter.

    This smoke test runs late in the full backend suite, where module cache or
    monkeypatch state from unrelated tests can pollute in-process app imports.
    A subprocess verifies the real gateway cold-start app behavior without
    weakening the endpoint requirement. The behavioral request is intentional:
    route-table internals differ across FastAPI/Starlette versions, but a real
    ASGI request to /api/v1/me must never return 404.
    """
    script = """
import asyncio
import json
import os
import sys

import httpx
import main
from app.api import build_router
from app.api.health import router as health_router

api_router = build_router()


def route_paths(routes):
    paths = []
    for route in routes:
        for attr in ("path", "path_format"):
            value = getattr(route, attr, "")
            if value and value not in paths:
                paths.append(value)
    return paths


app = main.create_application()


async def probe_me_endpoint():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        response = await client.get("/api/v1/me")
    return {
        "status_code": response.status_code,
        "body_prefix": response.text[:300],
    }


payload = {
    "cwd": os.getcwd(),
    "main_file": getattr(main, "__file__", None),
    "sys_path_head": sys.path[:6],
    "api_route_count": len(api_router.routes),
    "api_routes_head": route_paths(api_router.routes[:12]),
    "health_route_count": len(health_router.routes),
    "health_routes": route_paths(health_router.routes),
    "app_route_count": len(app.routes),
    "app_routes": sorted(route_paths(app.routes)),
    "me_probe": asyncio.run(probe_me_endpoint()),
}
print(json.dumps(payload, ensure_ascii=False))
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
    return json.loads(result.stdout.strip().splitlines()[-1])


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


def test_authenticated_me_endpoint_exists_in_gateway_app() -> None:
    diagnostics = _load_cold_gateway_route_diagnostics()
    probe = diagnostics["me_probe"]
    assert isinstance(probe, dict)
    assert probe["status_code"] != 404, json.dumps(
        diagnostics,
        ensure_ascii=False,
        sort_keys=True,
    )
    assert probe["status_code"] in (401, 403), json.dumps(
        diagnostics,
        ensure_ascii=False,
        sort_keys=True,
    )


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
