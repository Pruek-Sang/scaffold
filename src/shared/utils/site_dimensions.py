"""Pure dimensional consistency for explicitly rectangular lot descriptions."""
from __future__ import annotations

import math


SQM_PER_SQWAH = 4.0
RECTANGLE_AREA_SOURCE = "brief.site.rectangle_m"


def rectangle_area_sqw(width_m: float, depth_m: float) -> float:
    """Convert explicit rectangular dimensions to square wah without rounding."""
    sqm = width_m * depth_m
    if any(isinstance(v, bool) or not math.isfinite(v) or v <= 0
           for v in (width_m, depth_m, sqm, sqm / SQM_PER_SQWAH)):
        raise ValueError("NEEDS_CLARIFICATION: invalid rectangular lot dimensions")
    return sqm / SQM_PER_SQWAH


def rectangular_area_conflict(
    width_m: float | None, depth_m: float | None, area_sqw: float | None,
) -> dict[str, float] | None:
    if width_m is None or depth_m is None or area_sqw is None:
        return None
    if any(isinstance(value, bool) or not math.isfinite(value) or value <= 0
           for value in (width_m, depth_m, area_sqw)):
        raise ValueError("NEEDS_CLARIFICATION: lot dimensions and area must be finite positive numbers")
    measured = width_m * depth_m
    declared = area_sqw * SQM_PER_SQWAH
    inputs = {"width_m": width_m, "depth_m": depth_m, "area_sqw": area_sqw}
    if not math.isfinite(measured) or not math.isfinite(declared):
        return inputs
    # Floating-point arithmetic tolerance, not a survey/design discrepancy waiver.
    if math.isclose(measured, declared, rel_tol=1e-9, abs_tol=1e-6):
        return None
    return {**inputs, "rectangular_area_sqm": measured, "declared_area_sqm": declared,
            "difference_sqm": measured-declared}
