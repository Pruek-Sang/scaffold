"""
Fixture loader for canonical brief test data.

Provides helpers to load the canonical Thai residential brief and its expected
values for use in semantic (Wave 4) tests.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


_FIXTURE_DIR = Path(__file__).resolve().parent
_CANONICAL_BRIEF_PATH = _FIXTURE_DIR / "canonical_brief.json"
_canonical_brief_cache: dict[str, Any] | None = None


def load_canonical_brief() -> dict[str, Any]:
    """Load the canonical brief fixture JSON.

    Returns:
        dict with keys: brief_text_th, brief_text_en, expected_spec_values,
        expected_materialization, expected_text_in_artifacts.
    """
    global _canonical_brief_cache
    if _canonical_brief_cache is None:
        with open(_CANONICAL_BRIEF_PATH, encoding="utf-8") as f:
            _canonical_brief_cache = json.load(f)
    return _canonical_brief_cache


def canonical_brief_text() -> str:
    """Return the Thai brief text from the canonical fixture.

    Returns:
        Thai brief string.
    """
    return load_canonical_brief()["brief_text_th"]


def expected_spec_values() -> dict[str, Any]:
    """Return the expected spec values mapping.

    Returns:
        dict of dotted key paths to expected values.
    """
    return load_canonical_brief()["expected_spec_values"]


def expected_materialization() -> dict[str, Any]:
    """Return the expected materialization assertions.

    Returns:
        dict with floor_count, min_room_count, must_contain_kinds, room_type_counts.
    """
    return load_canonical_brief()["expected_materialization"]
