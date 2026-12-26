"""Current tests for File 05 live-test production safety rules."""

from __future__ import annotations

import pytest


pytestmark = [pytest.mark.current, pytest.mark.governance]


@pytest.fixture(autouse=True)
def isolated_origin(monkeypatch):
    monkeypatch.setenv("SCAFFOLD_ENV", "staging")
    monkeypatch.setenv("SCAFFOLD_DISPOSABLE_ORIGIN", "https://staging-scaffold-gateway.example.test")


def test_production_safety_check_allows_staging_throwaway_email(
    production_safety_check,
) -> None:
    production_safety_check(
        "https://staging-scaffold-gateway.example.test",
        "scenario-a@throwaway.scaffold.dev",
    )


def test_production_safety_check_blocks_production_like_url(
    production_safety_check,
) -> None:
    with pytest.raises(AssertionError, match="production-like URL"):
        production_safety_check(
            "https://scaffold-gateway-rc5mtgajza-as.a.run.app",
            "scenario-a@throwaway.scaffold.dev",
        )


def test_production_safety_check_blocks_real_email_domain(
    production_safety_check,
) -> None:
    with pytest.raises(AssertionError, match="throwaway test domain"):
        production_safety_check(
            "https://staging-scaffold-gateway.example.test",
            "owner@example.com",
        )


@pytest.mark.parametrize("endpoint", [
    "https://scaffold.prueksang.com",
    "https://scaffold-gateway-rc5mtgajza-as.a.run.app",
    "https://test-gateway.example.test@scaffold.prueksang.com",
    "https://production-test.example.test",
    "https://gateway.example.test/?name=staging",
    "http://staging-gateway.example.test",
])
def test_legacy_override_cannot_enable_writes(monkeypatch, endpoint):
    from tests.helpers.disposable_gateway import DisposableGateway

    monkeypatch.setenv("SCAFFOLD_ALLOW_PROD_LIVE_TESTS", "1")
    monkeypatch.setattr("requests.request", lambda *a, **k: pytest.fail("unexpected HTTP"))
    with pytest.raises(AssertionError, match="production-like"):
        DisposableGateway(endpoint, "@throwaway.scaffold.dev").post(endpoint + "/register")


def test_disposable_gateway_checks_domain_origin_and_redirects(monkeypatch):
    from unittest.mock import Mock

    from tests.helpers.disposable_gateway import DisposableGateway

    send = Mock()
    monkeypatch.setattr("requests.request", send)
    base = "https://staging-gateway.example.test"
    monkeypatch.setenv("SCAFFOLD_DISPOSABLE_ORIGIN", base)
    gateway = DisposableGateway(base, "@throwaway.scaffold.dev")
    with pytest.raises(AssertionError, match="throwaway"):
        gateway.post(base + "/register", json={"email": "someone@example.com"})
    with pytest.raises(AssertionError, match="outside"):
        gateway.get(base + ".elsewhere.test/path")
    with pytest.raises(AssertionError, match="throwaway"):
        DisposableGateway(base, "@example.com").get(base + "/health")
    send.assert_not_called()
    gateway.get(base + "/health", allow_redirects=True)
    send.assert_called_once_with("GET", base + "/health", allow_redirects=False)


@pytest.mark.parametrize("environment", ["prod", " Production "])
def test_production_environment_vetoes_an_approved_origin(monkeypatch, environment):
    from tests.helpers.disposable_gateway import DisposableGateway

    base = "https://staging-scaffold-gateway.example.test"
    gateway = DisposableGateway(base, "@throwaway.scaffold.dev")
    monkeypatch.setattr("requests.request", lambda *a, **k: pytest.fail("unexpected HTTP"))
    monkeypatch.setenv("SCAFFOLD_ENV", environment)
    with pytest.raises(AssertionError, match="SCAFFOLD_ENV"):
        gateway.post(base + "/register")


@pytest.mark.parametrize("approved", [None, "https://staging-scaffold-gateway.example.test"])
def test_disposable_account_needs_exact_origin(monkeypatch, approved):
    from tests.helpers.disposable_gateway import DisposableGateway

    if approved is None:
        monkeypatch.delenv("SCAFFOLD_DISPOSABLE_ORIGIN")
    else:
        monkeypatch.setenv("SCAFFOLD_DISPOSABLE_ORIGIN", approved)
    monkeypatch.setattr("requests.request", lambda *a, **k: pytest.fail("unexpected HTTP"))
    base = "https://staging-scaffold-gateway.example.test.other.test"
    with pytest.raises(AssertionError, match="SCAFFOLD_DISPOSABLE_ORIGIN"):
        DisposableGateway(base, "@throwaway.scaffold.dev").get(base + "/health")


def test_disposable_gateway_refuses_production_parent_domain(monkeypatch, production_safety_check):
    base = "https://test-gateway.prod.example.test"
    monkeypatch.setenv("SCAFFOLD_DISPOSABLE_ORIGIN", base)
    with pytest.raises(AssertionError, match="production-like"):
        production_safety_check(base, "scenario-a@throwaway.scaffold.dev")
