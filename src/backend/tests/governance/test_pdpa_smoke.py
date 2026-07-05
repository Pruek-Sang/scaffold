"""PDPA framework smoke tests from File 04.

These tests verify the automated compliance scaffold: checklist presence,
current safe endpoints, and future endpoint contracts.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi import FastAPI

pytestmark = [pytest.mark.current, pytest.mark.governance]

CHECKLIST_PATH = Path(__file__).with_name("PDPA_CHECKLIST.md")
BACKEND_MAIN_PATH = Path(__file__).resolve().parents[2] / "main.py"


def _load_gateway_create_application() -> Callable[[], FastAPI]:
    """Load the gateway app factory from src/backend/main.py explicitly.

    The repository also has src/ai/main.py. Importing the broad module name
    `main` makes this governance smoke test vulnerable to sys.path pollution
    in full-suite runs, so pin the gateway module by file path.
    """
    spec = importlib.util.spec_from_file_location(
        "scaffold_gateway_main_for_pdpa_smoke",
        BACKEND_MAIN_PATH,
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    create_application = getattr(module, "create_application", None)
    assert callable(create_application)
    assert Path(module.__file__).resolve() == BACKEND_MAIN_PATH
    return create_application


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
    create_application = _load_gateway_create_application()
    app = create_application()
    routes = {getattr(route, "path", "") for route in app.routes}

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
