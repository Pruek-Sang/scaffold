"""Current tests for File 05 live-test production safety rules."""

from __future__ import annotations

import pytest


pytestmark = [pytest.mark.current, pytest.mark.governance]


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
