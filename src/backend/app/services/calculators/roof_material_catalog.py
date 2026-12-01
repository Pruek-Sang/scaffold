"""Versioned reference material data, not a product or capacity approval.

Keep product form, stock dimension, standard and reference separate. A
finished machined diameter is not by itself the purchased stock diameter.
Legacy comparison values retain their original references and numerical
contract; no old frozen result is rewritten or promoted.
"""
from __future__ import annotations

import math

CATALOG_VERSION = "scaffold.roof_reference_material_catalog/1"
OVAKO_REFERENCE = "https://steelnavigator.ovako.com/steel-grades/s355j2/"
DILLINGER_REFERENCE = "https://service.dillinger.de/d/import/dop/dokumente/S355J2_EN10025-2-19_B_200201E1.pdf"
SD40_REFERENCE = "https://www.tisi.go.th/data/standard/fulltext/TIS-24-2559p.pdf"

# Product-declaration thickness intervals: upper bound inclusive.
_PLATE_ROWS = ((16.,355.),(40.,345.),(63.,335.),(80.,325.),
               (100.,315.),(150.,295.),(200.,285.),(250.,275.),(400.,265.))
# Historical bounded comparison used by the existing V6 link calculator.
# The Ovako grade row has no explicit product form in its mechanical table.
# Do not treat it as a certificate for a particular purchased round bar.
_LEGACY_ROWS = _PLATE_ROWS[:5]


def _lookup(rows, size_mm, lower):
    if (type(size_mm) not in (int,float) or not math.isfinite(size_mm)
            or not lower <= size_mm <= rows[-1][0]):
        raise ValueError("stock size outside reference material domain")
    return next(fy for upper,fy in rows if size_mm<=upper)


def legacy_s355j2_comparison_minima(size_mm):
    """Preserve the legacy 3-100 mm nominal comparison contract."""
    return _lookup(_LEGACY_ROWS,size_mm,3.),470.


def s355j2_plate_reference(size_mm):
    """Dillinger S355J2 DoP page 2, declared plate only, not round bar/RHS.

    Restrict this catalog to 3-400 mm; smaller thicknesses require a
    separate product selection. Actual procurement/condition, toughness
    and through-thickness applicability remain separate obligations.
    """
    fy=_lookup(_PLATE_ROWS,size_mm,3.)
    return {"catalog_version":CATALOG_VERSION,"product_form":"plate",
            "grade":"S355J2","standard":"EN 10025-2:2019",
            "reference":DILLINGER_REFERENCE,"reference_page":2,
            "nominal_stock_thickness_mm":size_mm,"fy_min_mpa":fy,
            "fu_min_mpa":470. if size_mm<=100. else 450.,
            "scope":"manufacturer_reference_properties_only",
            "actual_product_verified":False}


def sd40_reference():
    """TIS 24-2559 amendment and original Table 7 (printed page 6)."""
    return {"catalog_version":CATALOG_VERSION,"product_form":"deformed_rebar",
            "grade":"SD40","standard":"TIS 24-2559",
            "reference":SD40_REFERENCE,"reference_pdf_page":18,
            "reference_printed_page":6,"reference_table":7,
            "fy_min_mpa":390.,"fu_min_mpa":560.,
            "scope":"specified_product_minima_only","actual_product_verified":False}


def residential_material_defaults():
    """User-locked design assumptions, not installed material identities."""
    rebar=sd40_reference()
    return {"steel_grade":"S355","shaft_plate_grade":"S355J2",
            "steel_E_mpa":210000.,"steel_nu":.3,"steel_density_kg_m3":7850.,
            "concrete_grade":"C25/30","concrete_fck_mpa":25.,"concrete_E_mpa":30000.,
            "reinforcement_grade":rebar["grade"],"reinforcement_fy_min_mpa":rebar["fy_min_mpa"],
            "reinforcement_fu_min_mpa":rebar["fu_min_mpa"],"reinforcement_E_mpa":200000.}
