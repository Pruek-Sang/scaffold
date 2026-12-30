"""Founding level and pedestal of each foundation, from the grade beams that cross it.

A grade beam meets its column above the pad. The pad top therefore has to lie below the deepest beam
that crosses the pad in plan. The level is still an assumption until a soil report and an engineer confirm it.
"""
from __future__ import annotations

import math
from typing import Any

from app.services.calculators.foundation_source import FOOTING_TOP_BELOW_SLAB_M, PEDESTAL_MIN_SIZE_M

from .rc_detailing import compression_development_mm, hook_development_mm, hook_extension_m, tension_lap_mm

Row = dict[str, Any]
BEAM_GAP_M = 0.05  # ASSUMED blinding between the beam soffit and the pad.
LEVEL_STEP_M = 0.05
SOIL_UNIT_WEIGHT_KN_M3 = 18.0  # ASSUMED compacted fill over the pad. Needs the soil report.
LEVEL_STATUS = "ASSUMED"
MIN_PEDESTAL_RATIO = 0.005  # ACI 318-19 16.3.4.1 for the bars across a column to footing joint.
TIE_MM, TIE_PITCH_MM = 9, 150
# Cover to a bar in formed concrete that meets soil or weather: over 16 mm, then 16 mm and smaller.
EARTH_COVER_MM = (50.0, 40.0)
EARTH_COVER_REF = "มยผ. 1101-64 ตารางที่ 13, ACI 318-19 Table 20.5.1.3.1"


def default_top_m(underside_m: float) -> float:
    return round(underside_m - FOOTING_TOP_BELOW_SLAB_M, 4)


def crossing_beams(pad: Row, beams: list[Row]) -> list[Row]:
    """Grade beams whose plan rectangle overlaps the pad."""
    x0, y0 = float(pad["x_m"]), float(pad["y_m"])
    x1, y1 = x0 + float(pad["width_m"]), y0 + float(pad["length_m"])
    found = []
    for beam in beams:
        half = float(beam["width_m"]) / 2
        along_x = beam["axis"] == "X"
        bx0, bx1 = sorted((float(beam["start_x_m"]), float(beam["end_x_m"])))
        by0, by1 = sorted((float(beam["start_y_m"]), float(beam["end_y_m"])))
        if along_x:
            by0, by1 = by0 - half, by1 + half
        else:
            bx0, bx1 = bx0 - half, bx1 + half
        if min(x1, bx1) - max(x0, bx0) > 1e-6 and min(y1, by1) - max(y0, by0) > 1e-6:
            found.append(beam)
    return found


def required_top_m(pad: Row, beams: list[Row], underside_m: float) -> tuple[float, Row | None]:
    """The higher default level, or the first 50 mm step below the deepest crossing beam."""
    default = default_top_m(underside_m)
    crossing = crossing_beams(pad, beams)
    if not crossing:
        return default, None
    deepest = min(crossing, key=lambda b: (round(float(b["top_z_m"]) - float(b["depth_m"]), 6), str(b["beam_code"])))
    soffit = float(deepest["top_z_m"]) - float(deepest["depth_m"])
    if default <= soffit - BEAM_GAP_M + 1e-9:
        return default, None
    steps = math.ceil((default - (soffit - BEAM_GAP_M)) / LEVEL_STEP_M - 1e-9)
    return round(default - steps * LEVEL_STEP_M, 4), deepest


def surcharge(area_m2: float, height_m: float, side_m: float, count: int, concrete_gamma: float) -> tuple[float, float]:
    """Weight above the pad up to the slab: fill around the pedestals, then the pedestals themselves."""
    pedestals = count * side_m ** 2
    return SOIL_UNIT_WEIGHT_KN_M3 * height_m * max(0.0, area_m2 - pedestals), concrete_gamma * height_m * pedestals


def _axial_strength_kn(side_m: float, steel_mm2: float, material: Row) -> float:
    fc, fy = float(material["fc_mpa"]), float(material["fy_main_mpa"])
    return 0.65 * 0.80 * (0.85 * fc * (1e6 * side_m ** 2 - steel_mm2) + fy * steel_mm2) / 1000


def earth_cover_mm(bar_mm: int) -> float:
    return EARTH_COVER_MM[0] if bar_mm > 16 else EARTH_COVER_MM[1]


def starter_cover_mm(side_m: float, column_side: float, column_cover_mm: float) -> float:
    """Concrete outside a starter bar. It stands in line with the column bar, so only a wider pedestal adds cover."""
    return round(1000 * (side_m - column_side) / 2 + column_cover_mm + TIE_MM, 1)


def pedestal_side_m(column_side: float, design: Row, factored_pu_kn: float, material: Row, covers: Row) -> float:
    """At least the column and the smallest pedestal, in 50 mm steps until the starters have their cover against
    the soil and the short section carries Pu."""
    side = max(column_side, PEDESTAL_MIN_SIZE_M)
    needed = earth_cover_mm(int(design["bar_diameter_mm"]))
    while starter_cover_mm(side, column_side, float(covers["beam_column"])) < needed:
        side = round(side + LEVEL_STEP_M, 3)
    steel = int(design["bar_count"]) * math.pi * int(design["bar_diameter_mm"]) ** 2 / 4
    while _axial_strength_kn(side, steel, material) < factored_pu_kn and side < 1.0:
        side = round(side + LEVEL_STEP_M, 3)
    return side


def _pad_bar_mm(pad: Row) -> int:
    rebar = pad["rebar"]
    return int(rebar.get("diameter_mm") or max(int(r["diameter_mm"]) for r in rebar["bar_sets"]))


def _joint_steel_mm2(column: Row, design: Row, side: float, factored_pu_kn: float, material: Row) -> float:
    """Bars needed across the column joint and the pedestal to pad joint."""
    fc, fy = float(material["fc_mpa"]), float(material["fy_main_mpa"])
    # The grade beams join the column at the pedestal head, so the full load crosses the pedestal to pad joint and
    # only the storey load crosses the column joint. No credit for confinement by the wider part below.
    areas = (float(column["section_width_m"]) * float(column["section_depth_m"]) * 1e6, 1e6 * side ** 2)
    return max(max(MIN_PEDESTAL_RATIO * area, max(0.0, load - 0.65 * 0.85 * fc * area / 1000) * 1000 / (0.65 * fy))
               for area, load in zip(areas, (float(design["pu_kn"]), factored_pu_kn), strict=True))


def least_pad_depth_m(*, column: Row, design: Row, pad: Row, side: float, factored_pu_kn: float, factored_min_kn: float,
                      material: Row, covers: Row) -> float:
    """Pad depth, in 50 mm steps, that develops the starter bars in compression and hooks them for net uplift."""
    count, dia = int(design["bar_count"]), int(design["bar_diameter_mm"])
    steel = count * math.pi * dia ** 2 / 4
    need = compression_development_mm(dia, material, excess=_joint_steel_mm2(column, design, side, factored_pu_kn, material) / steel)
    if factored_min_kn < 0:
        need = max(need, hook_development_mm(dia, material))
    return round(0.05 * math.ceil((need + float(covers["footing_earth"]) + 2 * _pad_bar_mm(pad)) / 50 - 1e-9), 3)


def design_pedestal(
    *, label: str, column: Row, design: Row, pad: Row, underside_m: float, side: float, factored_pu_kn: float,
    factored_min_kn: float, material: Row, covers: Row, tie_pitch_mm: int = TIE_PITCH_MM,
) -> Row:
    """A short column with the starter bars of the column above. ACI 318-19 14.3.3, 16.3 and 25.4.9."""
    height = round(underside_m - float(pad["top_z_m"]), 4)
    count, dia = int(design["bar_count"]), int(design["bar_diameter_mm"])
    steel = count * math.pi * dia ** 2 / 4
    needed = _joint_steel_mm2(column, design, side, factored_pu_kn, material)
    embed = 1000 * float(pad["depth_m"]) - float(covers["footing_earth"]) - 2 * _pad_bar_mm(pad)
    develop = compression_development_mm(dia, material, excess=needed / steel)
    hook = hook_development_mm(dia, material)
    lap = tension_lap_mm(dia, material) / 1000
    rise = float(column["z_bottom_m"]) - float(pad["top_z_m"])
    phi_pn = _axial_strength_kn(side, steel, material)
    column_side = max(float(column["section_width_m"]), float(column["section_depth_m"]))
    cover, cover_needed = starter_cover_mm(side, column_side, float(covers["beam_column"])), earth_cover_mm(dia)
    checks = {"bars_across_joint": steel >= needed, "compression_development": embed >= develop,
              "axial": phi_pn >= factored_pu_kn, "earth_cover": cover >= cover_needed,
              # Net uplift at the pad needs a fully developed hook. Compression alone does not.
              "uplift": factored_min_kn >= 0 or embed >= hook}
    return {
        "pedestal_code": f"PED-{str(column['properties']['grid_ref'])}", "column_label": label,
        "side_m": side, "height_m": height, "bar_count": count, "bar_diameter_mm": dia,
        "tie_diameter_mm": TIE_MM, "tie_spacing_mm": tie_pitch_mm,
        "earth_cover_mm": cover, "earth_cover_required_mm": cover_needed, "earth_cover_ref": EARTH_COVER_REF,
        "embedment_mm": round(embed, 1), "compression_development_mm": develop, "hook_development_mm": hook,
        "tension_hook_developed": embed >= hook, "lap_m": lap,
        # Bottom hook, pad embedment, pedestal and slab depth, then one splice above the ground floor.
        "cut_length_m": round(hook_extension_m(dia) + embed / 1000 + rise + lap, 3),
        "steel_required_mm2": round(needed, 1), "steel_mm2": round(steel, 1),
        "phi_pn_kn": round(phi_pn, 3), "pu_kn": round(factored_pu_kn, 3), "pu_min_kn": round(factored_min_kn, 3),
        "checks": checks,
        "passed": all(checks.values()), "standard_ref": "ACI 318-19 14.3.3, 16.3.4, 25.4.9, 25.5",
        "status": "PRELIMINARY_ENGINEER_VERIFY",
    }
