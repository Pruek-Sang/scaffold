"""Source-bound limited member checks, never whole-roof structural approval."""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any, NoReturn

from app.services.calculators.civil import beam_deflection, beam_moment
from app.services.generators.roof_bearing_model import validate_roof_bearings
from app.services.generators.roof_structure_model import validate_roof_structure_layout

KEY = "member_calculations"
REPORT_KEY = "member_calculation_report"
SCHEMA = "scaffold.roof_member_calculations/1"
METHOD = "horizontal_simply_supported_solid_rectangular_udl"


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def validate_roof_member_calculations(plane: dict[str, Any], composition: dict[str, Any]) -> dict[str, Any] | None:
    """Recompute supported declared checks using real span, section and seats."""
    props = plane.get("properties") or {}
    if KEY not in props:
        if REPORT_KEY in props:
            raise ValueError("ROOF_MEMBER_CALC: report has no owning calculation source")
        return None
    owner = str(plane.get("id") or "")

    def fail(field: str, message: str) -> NoReturn:
        raise ValueError(f"ROOF_MEMBER_CALC:{owner}:properties.{KEY}.{field}: {message}")

    def positive(value: Any, field: str, *, zero: bool = False) -> float:
        if isinstance(value,bool) or not isinstance(value,(int,float)):
            fail(field,"finite numeric source required")
        try:
            number = float(value)
        except OverflowError:
            fail(field,"finite numeric source required")
        if not math.isfinite(number) or number < 0 or (not zero and number == 0):
            fail(field,"positive finite source required")
        return number

    raw = props[KEY]
    if not isinstance(raw,dict) or raw.get("schema") != SCHEMA:
        fail("schema","unsupported calculation source")
    layout = validate_roof_structure_layout(plane)
    if {"catalog_section", "catalog_sections_by_member"} & (props.get("structure_layout") or {}).keys():
        fail("method", "solid rectangular checks cannot use a catalog section envelope")
    if layout is None or raw.get("structure_layout_sha256") != layout.layout_sha256:
        fail("structure_layout_sha256","actual frozen member layout required")
    if not owner or raw.get("roof_plane_id") != owner:
        fail("roof_plane_id","actual owning roof required")
    bearings = validate_roof_bearings(plane,layout,composition)
    if raw.get("bearing_source_sha256") != _digest(props.get("structure_bearings")):
        fail("bearing_source_sha256","actual frozen bearing source required")
    rows = raw.get("members")
    if not isinstance(rows,list) or any(not isinstance(row,dict) for row in rows):
        fail("members","complete unique calculation inventory required")
    identities = [row.get("member_id") for row in rows]
    if any(not isinstance(identity,str) for identity in identities) or len(set(identities)) != len(identities) \
            or set(identities) != {member.id for member in layout.members}:
        fail("members","calculations must cover each actual member exactly once")
    inputs = {row["member_id"]:row for row in rows}
    contacts = {bearing.id:bearing for bearing in bearings}
    results = []
    for member in layout.members:
        row = inputs[member.id]
        field = f"members.{member.id}"
        if row.get("method") != METHOD:
            fail(field+".method","only horizontal simply supported solid rectangular UDL is supported")
        if any(key in row for key in ("span_m","span_mm","second_moment_m4","section_modulus_m3")):
            fail(field+".span","span and solid section properties must come from actual geometry")
        if abs(member.start_mm[2]-member.end_mm[2]) > 1e-6:
            fail(field+".method","inclined members require their own axial/transverse analysis")
        seats = [seat for seat in props.get("structure_bearings",{}).get("bearings",[])
                 if seat.get("member_id") == member.id]
        if (len(seats) != 2 or {seat["member_station"] for seat in seats} != {0.,1.}
                or len({seat["column_id"] for seat in seats}) != 2
                or any(seat["id"] not in contacts for seat in seats)):
            fail(field+".end supports","exactly two distinct actual end supports required")
        if any(abs(seat["seat_below_axis_mm"]-member.depth_mm/2) > 1e-6 for seat in seats):
            fail(field+".seat","solid rectangular method requires unnotched seats at the actual bottom face")
        if row.get("material") != member.material:
            fail(field+".material","material differs from actual member source")
        refs = ("section_basis_ref","material_basis_ref","load_basis_ref","limit_basis_ref")
        for ref in refs:
            if not isinstance(row.get(ref),str) or not row[ref].strip():
                fail(field+"."+ref,"nonempty independent source reference required")
        service = positive(row.get("service_load_kn_m"),field+".service_load_kn_m",zero=True)
        design = positive(row.get("design_load_kn_m"),field+".design_load_kn_m",zero=True)
        modulus = positive(row.get("elastic_modulus_mpa"),field+".elastic_modulus_mpa")
        bending = positive(row.get("bending_stress_limit_mpa"),field+".bending_stress_limit_mpa")
        shear = positive(row.get("shear_stress_limit_mpa"),field+".shear_stress_limit_mpa")
        ratio = positive(row.get("deflection_span_ratio"),field+".deflection_span_ratio")
        span = math.dist(member.start_mm,member.end_mm)/1000
        width,depth = member.width_mm/1000,member.depth_mm/1000
        try:
            inertia = width*depth**3/12
            section_modulus = inertia/(depth/2)
            engine = beam_moment(design,span)
            deflection = beam_deflection(service,span,E_mpa=modulus,I_m4=inertia)
            # The legacy engine rounds forces for display. Limit comparisons
            # must retain the exact source precision at the acceptance boundary.
            moment,shear_force = design*span**2/8,design*span/2
            moment_capacity = bending*1000*section_modulus
            shear_capacity = shear*1000*width*depth*2/3
            deflection_limit = span/ratio
        except (OverflowError,ZeroDivisionError) as exc:
            fail(field,f"source exceeds finite calculation range: {exc}")
        values = (span,inertia,section_modulus,moment,shear_force,moment_capacity,
                  shear_capacity,deflection,deflection_limit)
        if not all(math.isfinite(value) for value in values) or inertia <= 0 or deflection_limit <= 0:
            fail(field,"source exceeds finite calculation range")
        results.append({
            "member_id":member.id,"method":METHOD,"span_m":span,
            "second_moment_m4":inertia,"section_modulus_m3":section_modulus,
            "design_moment_knm":moment,"design_shear_kn":shear_force,
            "bending_capacity_knm":moment_capacity,"shear_capacity_kn":shear_capacity,
            "service_deflection_m":deflection,"deflection_limit_m":deflection_limit,
            "display_forces":engine,
            "checks":{"bending":"PASS" if moment <= moment_capacity else "FAIL",
                      "shear":"PASS" if shear_force <= shear_capacity else "FAIL",
                      "deflection":"PASS" if deflection <= deflection_limit else "FAIL"},
            "basis_refs":{key:row[key] for key in refs},
        })
    report = {"schema":"scaffold.roof_member_calculation_report/1","roof_plane_id":owner,
              "source_sha256":_digest(raw),"structure_layout_sha256":layout.layout_sha256,
              "bearing_source_sha256":raw["bearing_source_sha256"],
              "scope":"declared_horizontal_solid_rectangular_udl_only","whole_roof_approval":False,
              "members":results}
    if REPORT_KEY in props and props[REPORT_KEY] != report:
        fail(REPORT_KEY,"stored calculation report differs from actual source recomputation")
    return report
