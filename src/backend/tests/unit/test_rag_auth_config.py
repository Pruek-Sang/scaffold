"""Unit tests for RAG auth configuration settings.

Tests APP_RUNTIME_ROLE validation and production fail-closed validation
for RAG_SERVICE_URL, RAG_AUTH_MODE, and RAG_TIMEOUT added in Phase 21
(C3 Service-to-Service Auth).
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


class TestRagAuthConfig:
    """Validation of RAG auth settings at Settings construction time."""

    def test_rag_auth_default_is_local_bypass(self) -> None:
        """Default RAG_AUTH_MODE is 'local-bypass' (safe dev default)."""
        settings = Settings()
        assert settings.RAG_AUTH_MODE == "local-bypass"
        assert settings.RAG_SERVICE_URL == ""
        assert settings.RAG_TIMEOUT == 30
        assert settings.APP_RUNTIME_ROLE == "gateway"

    def test_app_runtime_role_default_is_gateway(self) -> None:
        """Default APP_RUNTIME_ROLE is 'gateway'."""
        settings = Settings()
        assert settings.APP_RUNTIME_ROLE == "gateway"

    def test_app_runtime_role_rag_passes(self) -> None:
        """APP_RUNTIME_ROLE='rag' is valid."""
        settings = Settings(APP_RUNTIME_ROLE="rag")
        assert settings.APP_RUNTIME_ROLE == "rag"

    def test_app_runtime_role_unknown_rejected(self) -> None:
        """Unknown APP_RUNTIME_ROLE raises ValidationError."""
        with pytest.raises(ValidationError) as exc_info:
            Settings(APP_RUNTIME_ROLE="worker")
        error_msg = str(exc_info.value)
        assert "must be one of" in error_msg.lower()

    # --- Gateway role tests (role-specific production checks) ---

    def test_gateway_production_rejects_local_bypass(self) -> None:
        """Production gateway must reject local-bypass auth mode."""
        with pytest.raises(ValidationError) as exc_info:
            Settings(
                ENVIRONMENT="production",
                APP_RUNTIME_ROLE="gateway",
                RAG_AUTH_MODE="local-bypass",
            )
        error_msg = str(exc_info.value)
        assert "not allowed in production" in error_msg.lower()

    def test_gateway_production_accepts_google_id_token(self) -> None:
        """Production gateway accepts google-id-token with a valid URL."""
        settings = Settings(
            ENVIRONMENT="production",
            APP_RUNTIME_ROLE="gateway",
            RAG_AUTH_MODE="google-id-token",
            RAG_SERVICE_URL="https://scaffold-rag-xxx.a.run.app",
        )
        assert settings.RAG_AUTH_MODE == "google-id-token"
        assert settings.RAG_SERVICE_URL == "https://scaffold-rag-xxx.a.run.app"

    def test_gateway_production_rejects_empty_url(self) -> None:
        """Production gateway with google-id-token but empty URL is rejected."""
        with pytest.raises(ValidationError) as exc_info:
            Settings(
                ENVIRONMENT="production",
                APP_RUNTIME_ROLE="gateway",
                RAG_AUTH_MODE="google-id-token",
                RAG_SERVICE_URL="",
            )
        error_msg = str(exc_info.value)
        assert "must be set in production" in error_msg.lower()

    # --- RAG role tests (no downstream RAG config required in production) ---

    def test_rag_role_production_allows_local_bypass(self) -> None:
        """Production rag role starts with local-bypass (has no downstream RAG)."""
        settings = Settings(
            ENVIRONMENT="production",
            APP_RUNTIME_ROLE="rag",
            RAG_AUTH_MODE="local-bypass",
        )
        assert settings.APP_RUNTIME_ROLE == "rag"
        assert settings.RAG_AUTH_MODE == "local-bypass"

    def test_rag_role_production_without_rag_service_url(self) -> None:
        """Production rag role starts without RAG_SERVICE_URL."""
        settings = Settings(
            ENVIRONMENT="production",
            APP_RUNTIME_ROLE="rag",
            RAG_AUTH_MODE="google-id-token",
            RAG_SERVICE_URL="",
        )
        assert settings.APP_RUNTIME_ROLE == "rag"
        assert settings.RAG_SERVICE_URL == ""

    # --- Cross-cutting tests ---

    def test_rag_auth_unknown_mode_rejected(self) -> None:
        """Unknown RAG_AUTH_MODE value raises ValidationError."""
        with pytest.raises(ValidationError) as exc_info:
            Settings(RAG_AUTH_MODE="invalid-mode")
        error_msg = str(exc_info.value)
        assert "must be one of" in error_msg.lower()

    def test_rag_auth_dev_local_bypass_passes(self) -> None:
        """Development environment with local-bypass passes validation."""
        settings = Settings(ENVIRONMENT="development", RAG_AUTH_MODE="local-bypass")
        assert settings.RAG_AUTH_MODE == "local-bypass"

    def test_rag_auth_dev_google_id_token_passes(self) -> None:
        """Development environment with google-id-token passes."""
        settings = Settings(
            ENVIRONMENT="development",
            RAG_AUTH_MODE="google-id-token",
        )
        assert settings.RAG_AUTH_MODE == "google-id-token"
