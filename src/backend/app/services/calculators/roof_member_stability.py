"""Conditional RHS member interaction for explicit lengths and tabulated ratings."""
from __future__ import annotations

import math
from typing import Any, NoReturn


def rhs_stability_checks(
    basis: Any, source: dict[str, Any], catalog: dict[str, Any], span_m: float,
    combinations: dict[str, Any],
) -> dict[str, Any]:
    """Bound EC3 6.61/6.62 for Class 1/2 RHS with Cmy=Cmz=1.

    The upper bounds kyy=kzz=1.8 and kyz=kzy=1.08 cover axial demand
    no greater than each declared buckling resistance. Lengths and the
    applicability of the non-torsional RHS assumption remain source inputs.
    """
    def fail(message: str) -> NoReturn:
        raise ValueError(f"ROOF_FRAME_ANALYSIS:rhs_member_stability: {message}")

    fields = {
        "profile_id", "material", "basis_ref", "restraint_basis_ref", "section_class",
        "non_torsional_rhs", "cm_y", "cm_z", "lateral_unrestrained_length_m",
        "lateral_table_length_m", "local_y_buckling_moment_knm", "local_z_buckling_moment_knm",
    }
    if not isinstance(basis, dict) or set(basis) != fields:
        fail("complete RHS applicability, restraint and resistance sources required")
    if (catalog.get("kind") != "rectangular_hollow_catalog"
            or basis["profile_id"] != catalog.get("profile_id") or basis["material"] != source["material"]):
        fail("basis must match the actual frozen hollow profile and material")
    for key in ("basis_ref", "restraint_basis_ref"):
        value = basis[key]
        if (not isinstance(value, str) or not value or value != value.strip()
                or len(value.encode()) > 512 or any(ord(c) < 32 for c in value)):
            fail(f"{key} requires a nonempty source reference")
    if (type(basis["section_class"]) is not int or basis["section_class"] not in (1, 2)
            or basis["non_torsional_rhs"] is not True):
        fail("Class 1 or 2 RHS declared non-susceptible to torsional deformation required")
    for key in ("cm_y", "cm_z", "lateral_unrestrained_length_m", "lateral_table_length_m",
                "local_y_buckling_moment_knm", "local_z_buckling_moment_knm"):
        value = basis[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            fail(f"{key} must be positive and finite")
        try:
            finite_value = float(value)
        except OverflowError:
            fail(f"{key} must be positive and finite")
        if not math.isfinite(finite_value) or finite_value <= 0:
            fail(f"{key} must be positive and finite")
    if basis["cm_y"] != 1. or basis["cm_z"] != 1.:
        fail("this bound requires explicit Cmy=Cmz=1")
    if not span_m <= basis["lateral_unrestrained_length_m"] <= basis["lateral_table_length_m"]:
        fail("declared lateral length must cover the physical span and fit the rated table length")
    axial = source.get("axial_compression_rating")
    bending = source.get("section_bending_rating")
    if not isinstance(axial, dict) or not isinstance(bending, dict) or "reduced_moment_row" not in bending:
        fail("validated axial and classified bending ratings required")
    reduced = bending["reduced_moment_row"]
    resistances = {}
    for axis in ("y", "z"):
        row = axial["axes"][f"local_{axis}"]
        if row["buckling_length_m"] < span_m:
            fail("effective lengths shorter than the physical span require a separate restraint method")
        moment = basis[f"local_{axis}_buckling_moment_knm"]
        if moment > bending[f"local_{axis}_knm"]:
            fail("buckling moment resistance exceeds pure section resistance")
        resistances[axis] = (min(row["resistance_kn"], axial["torsional_resistance_kn"]), moment)
    checks = {}
    for case, result in combinations.items():
        compression = max(0., result["axial_kn"][1])
        section_ratio = max(map(abs, result["axial_kn"])) / reduced["plastic_axial_resistance_kn"]
        y_axial, y_moment = resistances["y"]
        z_axial, z_moment = resistances["z"]
        y_bending = max(map(abs, result["moment_y_knm"])) / y_moment
        z_bending = max(map(abs, result["moment_z_knm"])) / z_moment
        equation_y = compression/y_axial + 1.8*y_bending + 1.08*z_bending
        equation_z = compression/z_axial + 1.08*y_bending + 1.8*z_bending
        if not all(math.isfinite(v) for v in (section_ratio, equation_y, equation_z)):
            fail("demands exceed finite calculation range")
        applicable = (compression <= min(y_axial, z_axial)
                      and section_ratio <= reduced["axial_ratio_limit"])
        checks[case] = {
            "scope": "declared_rhs_restraint_and_rating_bounds",
            "equation_6_61_upper_bound": equation_y, "equation_6_62_upper_bound": equation_z,
            "within_table_and_factor_bounds": applicable,
            "within_declared_bound": applicable and max(equation_y, equation_z) <= 1.,
        }
    return checks
