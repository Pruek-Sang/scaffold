"""Unit tests for APP_RUNTIME_ROLE enforcement in _get_rag_client_singleton.

Both the authoritative code guard and defence-in-depth CD env cleaning
are covered.  The singleton lifecycle is reset between tests to avoid
cross-contamination (unittest.mock.patch.dict on os.environ + module
reload would be fragile — testing via the public singleton getter with
a known-clean module state is preferred).
"""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import pytest

from app.core.config import settings
from app.api.rag import _get_rag_client_singleton


BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parents[1]


# Reset the singleton before each test by setting _rag_client_instance to None.
# This is safe because _rag_client_instance is a module-level variable and
# these tests do not depend on a live _rag_client_instance.
@pytest.fixture(autouse=True)
def _reset_rag_client_singleton() -> None:
    """Reset the module-level singleton before and after each test."""
    # The import above creates the module — reset before
    import app.api.rag as rag_module
    rag_module._rag_client_instance = None  # noqa: SLF001
    yield
    rag_module._rag_client_instance = None  # noqa: SLF001


class TestRuntimeRoleEnforcement:
    """Authoritative role enforcement: rag role NEVER creates a RagClient."""

    def test_gateway_role_creates_client_with_url(self) -> None:
        """gateway role with RAG_SERVICE_URL creates a singleton client."""
        with patch.multiple(
            settings,
            APP_RUNTIME_ROLE="gateway",
            RAG_SERVICE_URL="https://scaffold-rag-test.a.run.app",
            RAG_AUTH_MODE="google-id-token",
            RAG_TIMEOUT=30,
        ):
            client = _get_rag_client_singleton()
            assert client is not None, (
                "gateway role with RAG_SERVICE_URL should create RagClient"
            )

    def test_rag_role_returns_none_with_url(self) -> None:
        """rag role with stale RAG_SERVICE_URL returns None (authoritative)."""
        with patch.multiple(
            settings,
            APP_RUNTIME_ROLE="rag",
            RAG_SERVICE_URL="https://stale-rag-url.a.run.app",
            RAG_AUTH_MODE="local-bypass",
            RAG_TIMEOUT=30,
        ):
            client = _get_rag_client_singleton()
            assert client is None, (
                "rag role should NEVER create RagClient even with "
                "a stale RAG_SERVICE_URL present"
            )

    def test_rag_role_returns_none_without_url(self) -> None:
        """rag role without RAG_SERVICE_URL returns None (normal case)."""
        with patch.multiple(
            settings,
            APP_RUNTIME_ROLE="rag",
            RAG_SERVICE_URL="",
            RAG_AUTH_MODE="local-bypass",
            RAG_TIMEOUT=30,
        ):
            client = _get_rag_client_singleton()
            assert client is None

    def test_gateway_role_returns_none_without_url(self) -> None:
        """gateway role without RAG_SERVICE_URL returns None (in-process)."""
        with patch.multiple(
            settings,
            APP_RUNTIME_ROLE="gateway",
            RAG_SERVICE_URL="",
            RAG_AUTH_MODE="local-bypass",
            RAG_TIMEOUT=30,
        ):
            client = _get_rag_client_singleton()
            assert client is None

    def test_gateway_role_with_url_creates_singleton_once(self) -> None:
        """Calling _get_rag_client_singleton twice returns same instance."""
        with patch.multiple(
            settings,
            APP_RUNTIME_ROLE="gateway",
            RAG_SERVICE_URL="https://scaffold-rag-test.a.run.app",
            RAG_AUTH_MODE="google-id-token",
            RAG_TIMEOUT=30,
        ):
            client1 = _get_rag_client_singleton()
            client2 = _get_rag_client_singleton()
            assert client1 is not None
            assert client2 is not None
            assert client1 is client2, "should return the same singleton instance"

    def test_unknown_role_returns_none(self) -> None:
        """Unknown APP_RUNTIME_ROLE returns None (fail-safe)."""
        with patch.multiple(
            settings,
            APP_RUNTIME_ROLE="worker",
            RAG_SERVICE_URL="https://scaffold-rag-test.a.run.app",
            RAG_AUTH_MODE="local-bypass",
            RAG_TIMEOUT=30,
        ):
            # Note: Settings validator already rejects unknown roles at
            # construction time. This tests the runtime guard behaviour
            # assuming the process started with an unrecognised value.
            client = _get_rag_client_singleton()
            assert client is None, "unknown role must not create RagClient"


def test_rag_cold_start_does_not_import_gateway_document_stack() -> None:
    """RAG startup must not depend on gateway-only document packages."""
    script = r"""
import importlib.abc
import sys


class BlockGatewayDocumentDependency(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "pypdf" or fullname.startswith("pypdf."):
            raise ModuleNotFoundError("gateway-only pypdf import reached RAG startup")
        return None


sys.meta_path.insert(0, BlockGatewayDocumentDependency())
from src.ai.main import app

assert app.title.endswith("RAG Service")
assert any(getattr(route, "path", None) == "/health" for route in app.routes)
print("RAG_COLD_START_IMPORT_OK")
""".strip()
    env = os.environ.copy()
    env.update(
        {
            "APP_RUNTIME_ROLE": "rag",
            "DATABASE_URL": (
                "postgresql+asyncpg://user:password@localhost:5432/scaffold"
            ),
            "ENVIRONMENT": "production",
            "JWT_ALGORITHM": "HS256",
            "PYTHONPATH": os.pathsep.join(
                [
                    str(BACKEND_ROOT),
                    str(REPO_ROOT),
                    env.get("PYTHONPATH", ""),
                ]
            ),
            "RAG_SERVICE_URL": "",
            "SECRET_KEY": "rag-cold-start-test-only-not-secret",
        }
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=REPO_ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "RAG_COLD_START_IMPORT_OK" in result.stdout
