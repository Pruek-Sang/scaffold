"""Shared electrical supply basis for branch loads and HVAC."""
from __future__ import annotations

import math
from typing import Any

from .inputs import _profile_rules


def _branch_supply(
    spec: dict[str, Any], section_data: dict[str, Any] | None = None
) -> tuple[float, float]:
    """Use one phase-to-neutral voltage and power factor for HVAC and branch loads."""
    electrical = section_data if section_data is not None else spec.get("electrical")
    if not isinstance(electrical, dict):
        electrical = {}
    rules = _profile_rules(spec, "electrical")

    def resolve(key: str, path: str, aliases: tuple[str, ...], units: set[str]) -> float:
        section, field = path.split(".")
        group = electrical.get(section)
        if group is not None and not isinstance(group, dict):
            raise ValueError(f"Electrical design basis has invalid {section}")
        candidates = [(group or {}).get(field), electrical.get(path)]
        candidates.extend(electrical.get(alias) for alias in aliases)
        declared: dict[int, set[float]] = {}
        for raw in candidates:
            priority = 2
            if isinstance(raw, dict):
                if "value" not in raw:
                    raise ValueError(f"Electrical design basis has invalid {key}")
                source = raw.get("source")
                if source in ("system_default", "assumption", "default", "profile"):
                    continue  # The frozen profile owns defaults, including voltage_ln.
                if source == "inferred":
                    priority = 1
                unit = raw.get("unit")
                if unit is not None and (not isinstance(unit, str) or unit not in units):
                    raise ValueError(f"Electrical design basis has invalid {key} unit")
                raw = raw["value"]
            if raw is None or raw == "":
                continue
            declared.setdefault(priority, set()).add(checked(key, raw))
        if not declared:
            return checked(key, rules[key])
        values = declared[max(declared)]
        if len(values) != 1:
            raise ValueError(f"Electrical design basis has conflicting {key} values")
        return next(iter(values))

    def checked(key: str, raw: Any) -> float:
        if isinstance(raw, bool):
            raise ValueError(f"Electrical design basis has invalid {key}")
        try:
            number = float(raw)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"Electrical design basis has invalid {key}") from exc
        if not math.isfinite(number) or number <= 0 or (key == "power_factor" and number > 1):
            raise ValueError(f"Electrical design basis has invalid {key}={number}")
        return number

    return (
        resolve("voltage_ln", "supply.voltage", ("voltage_ln", "voltage"), {"V", "โวลต์"}),
        resolve("power_factor", "load_calc.power_factor", ("pf",), {"", "1", "pu"}),
    )
