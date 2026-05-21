"""Current tests for File 04 English-first fixture policy."""

from __future__ import annotations

import pytest

from tests.fixtures.loader import load_scenarios


pytestmark = [pytest.mark.current, pytest.mark.encoding]


def test_scenario_briefs_are_english_first() -> None:
    for scenario in load_scenarios().values():
        assert scenario.brief_en
        assert scenario.brief_en.isascii()


def test_document_expectations_use_stable_english_or_codes() -> None:
    for scenario in load_scenarios().values():
        assert all(code.isascii() for code in scenario.required_documents)
        assert all("-" in code or code.isupper() for code in scenario.required_documents)
