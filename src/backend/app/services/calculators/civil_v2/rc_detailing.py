"""Bar development, hook, lap and cut lengths per bar size. ACI 318-19 Chapter 25, metric equations.

The lengths follow the frozen concrete and steel strengths. They are preliminary values for the bar
list and the drawings. The engineer confirms seismic detailing, splice positions and bar congestion.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

BASIS = "ACI 318-19 25.3, 25.4, 25.5 (metric)"
HOOK_90_FACTOR = 13.5  # Centreline of a 12 db leg and its bend, measured beyond the outside of the hook.
CLASS_B = 1.3


def _up(value: float, step: int = 10) -> int:
    return int(step * math.ceil(value / step - 1e-9))


def tension_development_mm(diameter_mm: float, material: dict[str, Any], *, top_bar: bool = False) -> int:
    """Table 25.4.2.3 with clear spacing of at least two bar diameters and cover of at least one."""
    fc, fy = float(material["fc_mpa"]), float(material["fy_main_mpa"])
    factor = 2.1 if diameter_mm <= 19 else 1.7
    return max(300, _up(fy * (1.3 if top_bar else 1.0) / (factor * math.sqrt(fc)) * diameter_mm))


def tension_lap_mm(diameter_mm: float, material: dict[str, Any], *, top_bar: bool = False) -> int:
    """Class B splice, because every bar is spliced at the same place."""
    fc, fy = float(material["fc_mpa"]), float(material["fy_main_mpa"])
    factor = 2.1 if diameter_mm <= 19 else 1.7
    return max(300, _up(CLASS_B * fy * (1.3 if top_bar else 1.0) / (factor * math.sqrt(fc)) * diameter_mm))


def compression_development_mm(diameter_mm: float, material: dict[str, Any], *, excess: float = 1.0) -> int:
    """25.4.9.2 with the excess steel ratio of 25.4.10.1, never below 200 mm."""
    fc, fy = float(material["fc_mpa"]), float(material["fy_main_mpa"])
    return max(200, _up(max(0.24 * fy / math.sqrt(fc), 0.043 * fy) * diameter_mm * min(1.0, excess)))


def hook_development_mm(diameter_mm: float, material: dict[str, Any]) -> int:
    """25.4.3.1 for a 90 degree hook without credit for confining ties or side cover."""
    fc, fy = float(material["fc_mpa"]), float(material["fy_main_mpa"])
    length = fy * 1.6 * 1.25 * min(1.0, fc / 105 + 0.6) / (23 * math.sqrt(fc)) * diameter_mm ** 1.5
    return max(150, _up(8 * diameter_mm), _up(length))


def hook_extension_m(diameter_mm: float) -> float:
    """Extra cut length of one standard 90 degree hook beyond its straight embedment."""
    return round(HOOK_90_FACTOR * diameter_mm / 1000, 3)


def short_hooks(bundle: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Beam hooks that sit shorter in their support than 25.4.3.1 asks, one row per beam. Older Runs record no ends."""
    material, rows = bundle["profile"]["materials"], []
    for bar in (bundle.get("rebar_takeoff") or {}).get("rebar_rows") or ():
        placed = [1000 * float(end["embedment_m"]) for end in bar.get("ends") or () if end["kind"] == "hook"]
        need = hook_development_mm(int(bar["size_mm"]), material) if placed else 0
        if placed and min(placed) < need:
            rows.append({"code": str(bar["member_id"]), "size_mm": int(bar["size_mm"]),
                         "embedment_mm": round(min(placed)), "required_mm": need})
    return rows


def detailing_schedule(material: dict[str, Any], diameters: set[int]) -> list[dict[str, Any]]:
    """The lengths used by this Run, one row per main bar size."""
    return [{
        "diameter_mm": dia, "tension_mm": tension_development_mm(dia, material),
        "tension_top_mm": tension_development_mm(dia, material, top_bar=True),
        "lap_mm": tension_lap_mm(dia, material), "lap_top_mm": tension_lap_mm(dia, material, top_bar=True),
        "compression_mm": compression_development_mm(dia, material),
        "hook_mm": hook_development_mm(dia, material), "hook_leg_mm": 12 * dia, "bend_inside_mm": 6 * dia,
    } for dia in sorted(diameters)]
