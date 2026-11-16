"""Resolve nominal supply INPUT roles; never select or size a physical pipe."""
from __future__ import annotations

import math
from typing import Any


DEFAULT_SOURCES = frozenset({"system_default", "profile_default", "frozen_profile"})


def _nominal(value: object, path: str) -> int:
    try:
        number = float(value) if isinstance(value, (int, float, str)) and not isinstance(value, bool) else math.nan
    except (TypeError, ValueError):
        number = math.nan
    if not math.isfinite(number) or number <= 0 or not number.is_integer():
        raise ValueError(f"SANITARY_SUPPLY_INPUT:{path}:positive integer nominal mm required")
    return int(number)


def resolve_supply_input_roles(
    sanitary: dict[str, Any], rules: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    section = sanitary.get("water_supply", {})
    if not isinstance(section, dict):
        raise ValueError("SANITARY_SUPPLY_INPUT:water_supply must be a mapping")
    for role, profile_key in (("main", "main_supply_diameter_mm"),
                              ("branch", "supply_diameter_mm"),
                              ("riser", "riser_supply_diameter_mm")):
        key = f"pipe_size_{role}"
        path = f"sanitary.water_supply.{key}"
        candidates: list[dict[str, Any]] = []
        for representation, owner, field in (("nested", section, key), ("legacy_dotted", sanitary, f"water_supply.{key}")):
            if field not in owner:
                continue
            raw = owner[field]
            source, unit = "explicit_design_input", "mm"
            for _depth in range(8):
                if not isinstance(raw, dict) or "value" not in raw:
                    break
                source = str(raw.get("source") or source)
                unit = str(raw.get("unit") or unit)
                raw = raw["value"]
            if unit != "mm":
                raise ValueError(f"SANITARY_SUPPLY_INPUT:{path}:unit must be mm")
            nominal = None if raw is None and role == "main" else _nominal(raw, path)
            candidates.append({"nominal_mm": nominal, "input_path": path, "representation": representation,
                               "source": source, "unit": unit})
        selected: dict[str, Any]
        if not candidates:
            value = rules.get(profile_key)
            if value is None and role != "main":
                raise ValueError(f"SANITARY_SUPPLY_INPUT:{path}:missing frozen profile")
            selected = {"nominal_mm": _nominal(value, path) if value is not None else None,
                        "input_path": path, "representation": "frozen_profile" if value is not None else "missing",
                        "source": "frozen_profile" if value is not None else "needs_data", "unit": "mm"}
        else:
            selected = candidates[0]
            if len(candidates) == 2 and candidates[0]["nominal_mm"] != candidates[1]["nominal_mm"]:
                first_default = candidates[0]["source"] in DEFAULT_SOURCES
                second_default = candidates[1]["source"] in DEFAULT_SOURCES
                if not first_default and not second_default:
                    raise ValueError(f"SANITARY_SUPPLY_INPUT:{path}:conflicting explicit nominal inputs")
                if first_default and not second_default:
                    selected = candidates[1]
                selected = {**selected, "superseded_default": next(row for row in candidates if row is not selected)}
        results[role] = selected
    return results
