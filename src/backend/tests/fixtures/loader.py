"""Fixture loader for M0 production test hardening scenarios."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml


FIXTURE_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Scenario:
    """One production-hardening scenario from File 01."""

    id: str
    name: str
    brief_en: str
    expected_spec: dict[str, Any]
    required_documents: tuple[str, ...]
    flags: dict[str, bool] = field(default_factory=dict)


def _read_yaml(file_name: str) -> dict[str, Any]:
    path = FIXTURE_DIR / file_name
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{file_name} must contain a YAML mapping")
    return payload


@lru_cache(maxsize=1)
def load_scenarios() -> dict[str, Scenario]:
    """Load scenarios A-F keyed by scenario id."""

    payload = _read_yaml("scenarios.yaml")
    raw_scenarios = payload.get("scenarios")
    if not isinstance(raw_scenarios, list):
        raise ValueError("scenarios.yaml must contain a scenarios list")

    scenarios: dict[str, Scenario] = {}
    for raw in raw_scenarios:
        if not isinstance(raw, dict):
            raise ValueError("Each scenario must be a mapping")
        scenario_id = str(raw["id"])
        scenarios[scenario_id] = Scenario(
            id=scenario_id,
            name=str(raw["name"]),
            brief_en=str(raw["brief_en"]),
            expected_spec=dict(raw["expected_spec"]),
            required_documents=tuple(str(code) for code in raw["required_documents"]),
            flags={str(key): bool(value) for key, value in dict(raw.get("flags") or {}).items()},
        )
    return scenarios


def get_scenario(scenario_id: str) -> Scenario:
    """Return one scenario by id, raising a useful error if missing."""

    scenarios = load_scenarios()
    try:
        return scenarios[scenario_id]
    except KeyError as exc:
        raise KeyError(f"Unknown scenario id {scenario_id!r}") from exc


@lru_cache(maxsize=1)
def load_orientation_permutations() -> tuple[str, ...]:
    """Load the eight orientation values used by scenario permutations."""

    payload = _read_yaml("orientation_permutations.yaml")
    orientations = payload.get("orientations")
    if not isinstance(orientations, list):
        raise ValueError("orientation_permutations.yaml must contain orientations")
    return tuple(str(item) for item in orientations)


@lru_cache(maxsize=1)
def load_flag_combinations() -> tuple[dict[str, bool | str], ...]:
    """Load the documented flag-combination matrix."""

    payload = _read_yaml("flag_combinations.yaml")
    flags = payload.get("flags")
    if not isinstance(flags, list):
        raise ValueError("flag_combinations.yaml must contain flags")
    return tuple(dict(item) for item in flags)
