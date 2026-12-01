"""Bind changed declared wind to real geometry and unchanged local matrices.

Changing the external load does not change the elastic body stiffness.
All global actions, contact states and resistance results must nevertheless
be solved anew. No previous rating or response is carried across.
"""
from __future__ import annotations

import math
from copy import deepcopy
from typing import Any, NoReturn

from app.services.calculators.roof_declared_net_wind import (
    NET_DECLARATION_FIELDS,
    NET_WIND_BASIS_SCHEMA,
    compile_net_pressure_source,
)
from app.services.calculators.roof_multiport_reanalysis import physical_source_digest
from app.services.calculators.roof_normal_pressure_transfer import (
    INSET_SCHEMA,
    INSET_SCHEMAS,
    NET_INSET_SCHEMA,
    pressure_case_names,
)
from app.services.calculators.roof_wind_design import compile_declared_wind_cases


def fail(message: str) -> NoReturn:
    raise ValueError("ROOF_WIND_PROFILE: " + message)


def replace_wind_combinations(
    previous: dict[str, Any], old_cases: set[str], states: dict[str, str],
    new: dict[str, Any], classifications: dict[str, str],
) -> dict[str, Any]:
    """Preserve every non-wind combination and require ULS/SLS case coverage.

    Only previous declared normal-pressure cases are replaced. Projected
    gravity, other imposed loads and their existing independent combinations
    survive unchanged. Combination factors are declared, never invented.
    """
    if (not old_cases or not states or set(states)&old_cases
            or set(states.values()) != {"ULS", "SLS"}
            or not isinstance(new, dict) or not new or set(new) != set(classifications)
            or any(v not in ("ULS", "SLS") for v in classifications.values())):
        fail("distinct explicit replacement wind inventory and combination classifications required")
    preserved = {k: deepcopy(v) for k,v in previous.items() if not old_cases & set(v)}
    base_loads = {key for row in previous.values() for key in row} - old_cases
    if set(new)&set(preserved) or set(states)&base_loads:
        fail("wind may not replace an existing gravity or other non-wind load")
    seen = set()
    for name, row in new.items():
        if (not isinstance(row, dict) or not row or not set(row) <= base_loads | set(states)
                or any(type(v) not in (float,int) or not math.isfinite(v) or v < 0. for v in row.values())):
            fail("explicit finite nonnegative combination factors and known load cases required")
        wind = {k for k,v in row.items() if k in states and v > 0.}
        if len(wind)!=1 or any(states[k]!=classifications[name] for k in wind):
            fail("one active wind case matching each combination limit state required")
        if row.get("SELF_WEIGHT", 0.) <= 0.:
            fail("wind combinations require explicit positive self-weight factor")
        seen |= wind
    if seen != set(states):
        fail("every declared wind case must enter a matching combination")
    return {**preserved, **deepcopy(new)}


WIND_BASIS_SCHEMA = "scaffold.roof_declared_wind_basis/1"
THAI_WIND_BASIS_SCHEMA = "scaffold.roof_declared_wind_basis/2"
THAI_WIND_BASIS_SCHEMAS = (THAI_WIND_BASIS_SCHEMA, NET_WIND_BASIS_SCHEMA)
THAI_STRENGTH_METHOD = {
    "schema": "scaffold.thai_roof_gravity_wind_strength_combinations/1",
    "reference": "Thai Ministerial Regulation structural design 2566, clause 7(1)-(2), Gazette p8, 6 Sep 2023",
    "source": "https://ratchakitcha.soc.go.th/documents/140A054N0000000000400.pdf",
    "permanent_actions": ["COVERING_DEAD", "EQUIPMENT", "SELF_WEIGHT"],
    "imposed_actions": ["ROOF_LIVE"],
    "additional_diagnostic_actions": ["UPLIFT"],
    "scope": "gravity_and_wind_strength_factors_only",
}


def thai_strength_rows(source, packet):
    """Code-owned clause 7(1)-(2) factors for the bounded roof action family.

    Existing equipment is explicitly selected as permanently attached; do not
    classify unrecognized actions by name or drop them. UPLIFT is retained as
    a separate diagnostic, never used as a substitute for design wind.
    Pressure domain, other applicable actions, resistance standard and SLS
    are distinct design obligations. This method supplies no wind coefficients.
    """
    if packet.get("strength_combination_method") != THAI_STRENGTH_METHOD:
        fail("explicit Thai strength combination method required")
    vertical=source.get("projected_vertical_kn_m2_by_case")
    if (not isinstance(vertical,dict) or set(vertical)!={"COVERING_DEAD","EQUIPMENT","ROOF_LIVE","UPLIFT"}
            or any(type(v) not in (int,float) or not math.isfinite(v) for v in vertical.values())
            or any(vertical[k]>=0. for k in ("COVERING_DEAD","EQUIPMENT","ROOF_LIVE"))
            or vertical["UPLIFT"]<=0.):
        fail("complete bounded projected gravity and diagnostic uplift inventory required")
    cases=packet["cases"]
    wind=sorted(k for k,v in cases.items() if v["limit_state"]=="ULS")
    if not wind or set(cases)&(set(vertical)|{"SELF_WEIGHT"}):
        fail("distinct strength wind action inventory required")
    d=THAI_STRENGTH_METHOD["permanent_actions"]
    imposed_actions=THAI_STRENGTH_METHOD["imposed_actions"]
    rows={"THAI7_GRAVITY":{**dict.fromkeys(d,1.4),**dict.fromkeys(imposed_actions,1.7)}}
    for w in wind:
        rows["THAI7_"+w+"_COMBINED"]={**dict.fromkeys(d,1.05),**dict.fromkeys(imposed_actions,1.275),w:1.6}
        rows["THAI7_"+w+"_STABILIZING"]={**dict.fromkeys(d,.9),w:1.6}
    return rows


def validate_compiled_wind_basis(source: dict[str, Any]) -> None:
    """Recalculate all pressures from the frozen original numeric declaration."""
    packet = source["wind_design_basis"]
    fields = {"schema", "basis_kind", "site_ref", "coefficient_domain_ref", "ground_elevation_mm",
              "site", "cases", "combinations", "classifications"}
    if not isinstance(packet,dict):
        fail("complete explicit wind basis packet required")
    if packet.get("schema") in THAI_WIND_BASIS_SCHEMAS:
        fields.add("strength_combination_method")
    net = packet.get("schema") == NET_WIND_BASIS_SCHEMA
    if net:
        fields.add("pressure_level")
    if (set(packet)!=fields or packet["schema"] not in (WIND_BASIS_SCHEMA, *THAI_WIND_BASIS_SCHEMAS)
            or net != (source.get("schema") == NET_INSET_SCHEMA)
            or (net and packet["basis_kind"] != "declared_project")
            or packet["basis_kind"] not in ("synthetic_qa", "declared_project")):
        fail("complete explicit wind basis packet required")
    ground = packet["ground_elevation_mm"]
    if type(ground) not in (int,float) or not math.isfinite(ground):
        fail("finite ground datum required")
    plain = {k:v for k,v in source.items() if k!="wind_design_basis"}
    if net:
        compiled = compile_net_pressure_source(plain, {k: packet[k] for k in NET_DECLARATION_FIELDS})
    else:
        args = {k:packet[k] for k in ("site_ref", "coefficient_domain_ref", "site", "cases")}
        compiled = compile_declared_wind_cases(plain, **args)
    if compiled != plain:
        fail("compiled pressure differs from original wind basis")
    states = {k:v["limit_state"] for k,v in packet["cases"].items()}
    combos = packet["combinations"]
    if not isinstance(combos,dict) or not combos:
        fail("explicit wind combinations required")
    # Reuse the classification checker, with no preserved gravity combos.
    base = {k for row in combos.values() if isinstance(row,dict) for k in row} - set(states)
    marker = "__OLD_WIND_BASIS_VALIDATION__"
    if marker in states or marker in base:
        fail("reserved validation case name")
    previous = {"__OLD__":{marker:1., **{k:1. for k in base}}}
    replace_wind_combinations(previous,{marker},states,combos,packet["classifications"])
    if packet["schema"] in THAI_WIND_BASIS_SCHEMAS:
        expected=thai_strength_rows(source,packet)
        expected.pop("THAI7_GRAVITY")
        if any(combos.get(k)!=v or packet["classifications"].get(k)!="ULS" for k,v in expected.items()):
            fail("missing or altered Thai clause 7 wind combination")


def validate_frame_wind_basis(plane: dict[str, Any], raw: dict[str, Any]) -> None:
    """Verify the exact declared height, pressure and combination source on replay."""
    source = raw.get("roof_normal_pressure_transfer", {})
    packet = source.get("wind_design_basis")
    if packet is None:
        return
    validate_compiled_wind_basis(source)
    actual_height = max(float(p[2]) for f in plane["properties"]["solved_geometry"]["faces"]
                        for p in f["vertices_mm"])
    if not math.isclose(packet["site"]["building_height_m"],
                        (actual_height-packet["ground_elevation_mm"])/1000.,
                        rel_tol=0.,abs_tol=1e-6):
        fail("frozen wind height differs from roof and ground datum")
    winds = set(packet["cases"])
    actual = {k:v for k,v in raw["load_combinations"].items() if set(v)&winds}
    if actual != packet["combinations"]:
        fail("actual wind combinations differ from frozen wind basis")
    if packet["schema"] in THAI_WIND_BASIS_SCHEMAS:
        required=thai_strength_rows(source,packet)
        load_cases=set(raw["load_cases"])
        if (load_cases!=set(source["projected_vertical_kn_m2_by_case"])|winds|{"SELF_WEIGHT"}
                or any(raw["load_combinations"].get(k)!=v for k,v in required.items())):
            fail("Thai clause 7 source inventory or required strength combination differs")


def prepare_declared_wind_profile(
    snapshot: dict[str, Any], profile: dict[str, Any],
    wind_by_roof: dict[str, Any], combinations: dict[str, Any],
    classifications: dict[str, str], *, basis_kind: str,
) -> dict[str, Any]:
    """Compile and bind new ULS/SLS pressure fields on the frozen roof geometry.

    wind_by_roof holds explicit site, ground elevation, domain reference and
    signed coefficient fields. The declarations are not independently
    established design coefficients; any unknown site/domain stays unknown.
    The returned profile goes through the ordinary canonical frame solver.
    """
    from app.services.calculators.roof_framing_draft import propose_roof_framing

    if basis_kind not in ("synthetic_qa", "declared_project"):
        fail("explicit synthetic or declared project basis kind required")
    candidate = deepcopy(profile)
    g = candidate["gravity_analysis"]
    matrices = g.pop("multiport_joint_stiffness_by_roof", None)
    catalog = g.pop("multiport_qualification_catalog", None)
    if (not matrices or catalog not in (None, [])
            or any(k in g for k in ("joint_assessments_by_roof", "joint_rating_catalog",
                   "joint_qualification_catalog", "contact_qualification_catalog",
                   "contact_envelopes_by_column", "vertical_contact_ratings_by_column"))):
        fail("unrated physical matrix seed required")
    before = propose_roof_framing(snapshot, candidate)["ancillary_geometry"]["roof_planes"]
    roofs = {r["id"]: r for r in before}
    if (not roofs or set(roofs)!=set(matrices) or set(roofs)!=set(wind_by_roof)
            or set(roofs)!=set(g.get("normal_pressure_transfer_by_roof", {}))):
        fail("every actual physical roof requires an explicit wind declaration")
    prior_cases = None
    states = None
    for rid,roof in roofs.items():
        props = roof["properties"]
        source = props["frame_analysis"]["roof_normal_pressure_transfer"]
        declaration = wind_by_roof[rid]
        if set(declaration)!={"site_ref","coefficient_domain_ref","ground_elevation_mm","site","cases"}:
            fail("complete site, reference datum and coefficient declaration required")
        ground = declaration["ground_elevation_mm"]
        height = max(float(p[2]) for f in props["solved_geometry"]["faces"] for p in f["vertices_mm"])
        if (type(ground) not in (int,float) or not math.isfinite(ground)
                or not math.isclose(declaration["site"]["building_height_m"], (height-ground)/1000,
                                    rel_tol=0., abs_tol=1e-6)):
            fail("declared building height differs from actual highest roof and ground datum")
        if source.get("schema")!="scaffold.roof_normal_pressure_transfer/4":
            fail("complete cut-body pressure attachment schema required")
        cases = set(source["cases"])
        current = {k:v["limit_state"] for k,v in declaration["cases"].items()}
        if prior_cases is not None and (prior_cases!=cases or states!=current):
            fail("same old and new wind case inventory on every roof required")
        prior_cases,states = cases,current
        kwargs = {k:v for k,v in declaration.items() if k!="ground_elevation_mm"}
        plain = {k:v for k,v in source.items() if k!="wind_design_basis"}
        compiled = compile_declared_wind_cases(plain, **kwargs)
        compiled["wind_design_basis"] = {"schema":WIND_BASIS_SCHEMA, "basis_kind":basis_kind,
            **deepcopy(declaration), "combinations":deepcopy(combinations),
            "classifications":deepcopy(classifications)}
        validate_compiled_wind_basis(compiled)
        g["normal_pressure_transfer_by_roof"][rid] = compiled
    assert prior_cases is not None and states is not None
    g["combinations"] = replace_wind_combinations(g["combinations"], prior_cases, states,
                                                   combinations, classifications)
    after = propose_roof_framing(snapshot, candidate)["ancillary_geometry"]["roof_planes"]
    if {r["id"] for r in after} != set(roofs):
        fail("roof inventory changed")
    for roof in after:
        rid = roof["id"]
        old = roofs[rid]["properties"]["frame_analysis"]
        new = roof["properties"]["frame_analysis"]
        if matrices[rid]["physical_source_sha256"]!=physical_source_digest(old):
            fail("previous matrix does not belong to the seed frame")
        a,b = old["roof_normal_pressure_transfer"],new["roof_normal_pressure_transfer"]
        if {k:v for k,v in a.items() if k not in ("cases","transfer_basis_ref","wind_design_basis")} != {
                k:v for k,v in b.items() if k not in ("cases","transfer_basis_ref","wind_design_basis")}:
            fail("wind change may not alter physical attachment or projected load basis")
        restored = {**new, **{k:old[k] for k in ("roof_normal_pressure_transfer","load_cases","load_combinations")}}
        if physical_source_digest(restored)!=physical_source_digest(old):
            fail("non-wind physical source changed; regenerate the matrices instead")
        matrices[rid]["physical_source_sha256"] = physical_source_digest(new)
    g["multiport_joint_stiffness_by_roof"] = matrices
    g["multiport_qualification_catalog"] = []
    return candidate

def prepare_thai_strength_profile(snapshot, profile):
    """Append all required clause 7 gravity/wind cases, then bind unchanged K/g.

    This does not relabel diagnostic coefficients as project design loads.
    Keep prior combinations as additional comparison cases and preserve the
    independent no-wind baselines used by the existing SLS method.
    """
    from app.services.calculators.roof_shell_matrix_producer import (
        prepare_changed_receiver_profile,
    )

    candidate=deepcopy(profile)
    g=candidate["gravity_analysis"]
    if not g.pop("multiport_joint_stiffness_by_roof",None) or g.pop("multiport_qualification_catalog",None)!=[]:
        fail("unrated matrix seed required")
    required=None
    sources=g["normal_pressure_transfer_by_roof"]
    if not sources:
        fail("actual pressure source required")
    for source in sources.values():
        validate_compiled_wind_basis(source)
        packet=source["wind_design_basis"]
        if packet["schema"]!=WIND_BASIS_SCHEMA:
            fail("new clause 7 policy requires original wind basis")
        packet["schema"]=THAI_WIND_BASIS_SCHEMA
        packet["strength_combination_method"]=deepcopy(THAI_STRENGTH_METHOD)
        rows=thai_strength_rows(source,packet)
        if required is not None and required!=rows:
            fail("all actual roofs require same action inventory")
        required=rows
        for k,v in rows.items():
            if k=="THAI7_GRAVITY":
                continue
            if k in packet["combinations"]:
                fail("reserved clause 7 combination name already used")
            packet["combinations"][k]=deepcopy(v)
            packet["classifications"][k]="ULS"
        validate_compiled_wind_basis(source)
    if set(required)&set(g["combinations"]):
        fail("reserved clause 7 combination name already used")
    g["combinations"].update(deepcopy(required))
    def no_worker(request):
        fail("load change altered physical receiver request")
    revised,changed=prepare_changed_receiver_profile(snapshot,profile,candidate,no_worker)
    if any(changed.values()):
        fail("load-only revision must retain every identical local matrix")
    return revised

def reference_pressure_cases(plane, *, site, ground_elevation_mm,
                             strength_kn_m2, service_kn_m2):
    """Four signed uniform-face comparison patterns for an actual gable.

    Prescribed NET pressure is an explicit comparison input, not a wind
    coefficient or upper bound on real wind. Encode it in the existing
    two-surface transfer convention as an equivalent net coefficient.
    No actual direction, edge peak, shielding or underside coefficient
    is inferred. This is deliberately ineligible for engineering ratings.
    """
    from itertools import product
    from shapely.geometry import Polygon, box
    from app.services.calculators.roof_wind_design import dpt_reference_pressure

    if (any(type(v) not in (float,int) or not math.isfinite(v) or v<=0.
            for v in (strength_kn_m2,service_kn_m2))
            or service_kn_m2>strength_kn_m2
            or type(ground_elevation_mm) not in (float,int)
            or not math.isfinite(ground_elevation_mm)):
        fail("explicit positive reference pressure magnitudes required")
    rows=plane["properties"]["solved_geometry"]["faces"]
    if len(rows)!=2 or len({r["id"] for r in rows})!=2:
        fail("two actual rectangular gable faces required")
    h=(max(v[2] for r in rows for v in r["vertices_mm"])-ground_elevation_mm)/1000.
    if not math.isclose(h,site["building_height_m"],rel_tol=0.,abs_tol=1e-6):
        fail("reference height must match actual roof")
    faces=[]
    for row in sorted(rows,key=lambda r:r["id"]):
        poly=Polygon([v[:2] for v in row["vertices_mm"]])
        bounds=list(poly.bounds)
        if not poly.is_valid or poly.area<=0 or poly.symmetric_difference(box(*bounds)).area>1e-3:
            fail("actual rectangular projected roof faces required")
        faces.append((row["id"],bounds,poly))
    if faces[0][2].intersection(faces[1][2]).area>1e-3:
        fail("overlapping actual roof faces")
    cases={}
    for state,magnitude in (("ULS",strength_kn_m2),("SLS",service_kn_m2)):
        q=dpt_reference_pressure(**site,limit_state=state,z_m=h)["effective_q_kn_m2"]
        for signs in product((-1,1),repeat=2):
            name="REF_"+state+"_"+"".join("P" if sign==1 else "N" for sign in signs)
            zones={}
            for (fid,bounds,_),sign in zip(faces,signs,strict=True):
                zones[fid]={"face_id":fid,"projected_bounds_mm":bounds,
                    "basis_ref":"Prescribed net reference pressure; equivalent coefficient only",
                    "z_external_m":h,"z_opposite_m":h,
                    "c_external":-sign*magnitude/q,"c_opposite":0.}
            cases[name]={"limit_state":state,
                         "basis_ref":"Synthetic reference pressure comparison, not design wind",
                         "pressure_zones":zones}
    return cases


def prepare_reference_pressure_scenario(snapshot,profile,*,strength_kn_m2,service_kn_m2):
    """Replay a new explicit net-pressure scenario on the existing V2 model.

    Preserve the physical assembly, independent nonwind cases and local
    receiver matrices. Remove the old comparison wind cases, compile the
    four sign patterns at each limit state and recompute all actions anew.
    The synthetic QA flag is intentional; never emit reviewed load evidence.
    """
    from app.services.calculators.roof_framing_draft import propose_roof_framing
    from app.services.calculators.roof_shell_matrix_producer import prepare_changed_receiver_profile

    seed=profile["gravity_analysis"]
    if seed.get("multiport_qualification_catalog")!=[]:
        fail("unrated reference scenario seed required")
    roofs=propose_roof_framing(snapshot,profile)["ancillary_geometry"]["roof_planes"]
    candidate=deepcopy(profile)
    g=candidate["gravity_analysis"]
    g.pop("multiport_joint_stiffness_by_roof")
    sources=g["normal_pressure_transfer_by_roof"]
    if not roofs or set(sources)!={r["id"] for r in roofs}:
        fail("complete actual roof source required")
    new_combos=None
    for plane in roofs:
        rid=plane["id"]
        old=sources[rid]
        validate_compiled_wind_basis(old)
        packet=old["wind_design_basis"]
        if packet["schema"]!=THAI_WIND_BASIS_SCHEMA or packet["basis_kind"]!="synthetic_qa":
            fail("existing unqualified Thai V2 comparison seed required")
        site=deepcopy(packet["site"])
        ground=packet["ground_elevation_mm"]
        cases=reference_pressure_cases(plane,site=site,ground_elevation_mm=ground,
                    strength_kn_m2=strength_kn_m2,service_kn_m2=service_kn_m2)
        declaration={"site_ref":"Retained synthetic reference site, not project site",
                     "coefficient_domain_ref":"Prescribed signed uniform-face net pressure; not design wind",
                     "site":site,"cases":cases}
        plain={k:v for k,v in old.items() if k!="wind_design_basis"}
        compiled=compile_declared_wind_cases(plain,**declaration)
        basis={"schema":THAI_WIND_BASIS_SCHEMA,"basis_kind":"synthetic_qa",
               "ground_elevation_mm":ground,**declaration,
               "strength_combination_method":deepcopy(THAI_STRENGTH_METHOD)}
        required=thai_strength_rows(compiled,basis)
        base=g["combinations"].get("G")
        if base!=dict.fromkeys(("SELF_WEIGHT","COVERING_DEAD","EQUIPMENT","ROOF_LIVE"),1.):
            fail("explicit independent service reference G required")
        winds={k:v for k,v in required.items() if k!="THAI7_GRAVITY"}
        classes=dict.fromkeys(winds,"ULS")
        for name,row in cases.items():
            if row["limit_state"]=="SLS":
                combo="C_"+name
                winds[combo]={**base,name:1.}
                classes[combo]="SLS"
        basis.update(combinations=winds,classifications=classes)
        compiled["wind_design_basis"]=basis
        validate_compiled_wind_basis(compiled)
        replaced=replace_wind_combinations(seed["combinations"],set(old["cases"]),
                    {k:v["limit_state"] for k,v in cases.items()},winds,classes)
        if replaced.get("THAI7_GRAVITY")!=required["THAI7_GRAVITY"]:
            fail("gravity design combination must remain unchanged")
        if new_combos is not None and new_combos!=replaced:
            fail("same actual reference combinations required for all roofs")
        new_combos=replaced
        sources[rid]=compiled
    g["combinations"]=new_combos
    def no_worker(_):
        fail("pressure-only scenario altered physical receiver request")
    revised,changed=prepare_changed_receiver_profile(snapshot,profile,candidate,no_worker)
    if any(changed.values()):
        fail("pressure-only scenario must preserve every actual local matrix")
    return revised

def compile_project_wind_replacement(plane, old, previous, declaration, service_combinations):
    """Compile newly declared project wind pressures and Thai combinations.

    The caller supplies two-surface coefficients or unfactored signed net
    fields and explicit service combinations. No prior diagnostic coefficient, site,
    review document or assembly rating is inherited. A declaration is not
    independent evidence of aerodynamic applicability.
    """
    from app.services.calculators.roof_thai_grid_sls import wind_increment_pairs

    validate_compiled_wind_basis(old)
    if not isinstance(declaration, dict):
        fail("complete explicit project wind declaration required")
    net = "pressure_level" in declaration
    fields = NET_DECLARATION_FIELDS if net else NET_DECLARATION_FIELDS - {"pressure_level"}
    if (old["wind_design_basis"]["schema"] not in THAI_WIND_BASIS_SCHEMAS
            or old["schema"] not in INSET_SCHEMAS or set(declaration) != fields):
        fail("complete explicit project declaration and Thai cut-body seed required")
    ground=declaration["ground_elevation_mm"]
    site = declaration["site"]
    declared_height = site.get("building_height_m") if isinstance(site, dict) else None
    if type(declared_height) not in (int, float) or not math.isfinite(declared_height):
        fail("finite declared building height required")
    height=max(v[2] for f in plane["properties"]["solved_geometry"]["faces"] for v in f["vertices_mm"])
    if (type(ground) not in (int,float) or not math.isfinite(ground)
            or not math.isclose((height-ground)/1000.,declared_height,
                                rel_tol=0.,abs_tol=1e-6)):
        fail("declared building height differs from actual roof and ground")
    if old["roof_geometry_sha256"]!=plane["properties"]["solved_geometry"]["geometry_sha256"]:
        fail("actual roof geometry differs from prior pressure source")
    plain={k:v for k,v in old.items() if k!="wind_design_basis"}
    if net:
        source = compile_net_pressure_source(plain, declaration)
    else:
        args = {k: v for k, v in declaration.items() if k != "ground_elevation_mm"}
        source = compile_declared_wind_cases({**plain, "schema": INSET_SCHEMA}, **args)
    packet={"schema":NET_WIND_BASIS_SCHEMA if net else THAI_WIND_BASIS_SCHEMA,"basis_kind":"declared_project",
            **deepcopy(declaration),"strength_combination_method":deepcopy(THAI_STRENGTH_METHOD)}
    required=thai_strength_rows(source,packet)
    states={k:v["limit_state"] for k,v in declaration["cases"].items()}
    winds={k:v for k,v in required.items() if k!="THAI7_GRAVITY"}
    if (not isinstance(service_combinations,dict) or not service_combinations
            or set(service_combinations)&set(required)):
        fail("distinct explicit project service combinations required")
    classes={**dict.fromkeys(winds,"ULS"),**dict.fromkeys(service_combinations,"SLS")}
    winds.update(deepcopy(service_combinations))
    packet.update(combinations=winds,classifications=classes)
    source["wind_design_basis"]=packet
    pressure_case_names(source)
    # Check the same diagnostic-source reference veto as the archive, before
    # an expensive solve. This is only a veto, not an authenticity check.
    refs=[packet["site_ref"],packet["coefficient_domain_ref"],source["transfer_basis_ref"]]
    refs.extend(row["basis_ref"] for row in declaration["cases"].values())
    refs.extend(zone["basis_ref"] for row in declaration["cases"].values()
                for zone in row["pressure_zones"].values())
    if any(any(word in ref.lower() for word in
               ("synthetic","diagnostic","not a design case","not design wind","design wind unverified"))
           for ref in refs):
        fail("diagnostic references cannot be relabelled as project declarations")
    combos=replace_wind_combinations(previous,set(old["cases"]),states,winds,classes)
    if combos.get("THAI7_GRAVITY")!=required["THAI7_GRAVITY"]:
        fail("existing Thai gravity basis must remain unchanged")
    if len(combos)>32:
        fail("project load combinations exceed bounded canonical solver inventory")
    raw={"roof_normal_pressure_transfer":source,"load_combinations":combos,
         "load_cases":sorted(set(source["projected_vertical_kn_m2_by_case"])|set(states)|{"SELF_WEIGHT"})}
    validate_frame_wind_basis(plane,raw)
    pairs=wind_increment_pairs(raw)
    if pairs["unmatched"] or set(pairs["pairs"])!=set(service_combinations):
        fail("every project wind service combination requires a unique independent baseline")
    return source,combos


def prepare_project_wind_replacement(
    snapshot, profile, wind_by_roof, service_combinations, *, enclosure_sha256=None, domain_method=None,
):
    """Prepare a fresh project-declared V2 candidate, not a rated result.

    Retain local stiffness only if every actual body request is unchanged.
    Validate geometric pressure partition/transfer on the actual cut model
    before a global solve. Previous reviewed envelopes must not cross the
    wind revision; independent evidence is attached only after review.
    """
    from app.services.calculators.roof_framing_draft import propose_roof_framing
    from app.services.calculators.roof_normal_pressure_transfer import pressure_transfer
    from app.services.calculators.roof_shell_matrix_producer import prepare_changed_receiver_profile
    from app.services.calculators.roof_thai_sls import validate_request
    from app.services.generators.roof_structure_model import validate_roof_structure_layout

    seed=profile["gravity_analysis"]
    if seed.get("multiport_qualification_catalog")!=[] or not seed.get("multiport_joint_stiffness_by_roof"):
        fail("unrated physical Thai V2 seed required")
    preview = propose_roof_framing(snapshot, profile)
    roofs = preview["ancillary_geometry"]["roof_planes"]
    if domain_method is not None and enclosure_sha256 is None:
        fail("an enclosure checksum is required for the selected geometry screen")
    if enclosure_sha256 is not None:
        from app.services.calculators.roof_framing_draft import _full_bearing_composition
        from app.services.calculators.roof_load_review_scope import draft_context, wind_enclosure_digest

        if len(roofs) != 1:
            fail("project wind intake requires a single frozen enclosure source")
        plane, = roofs
        context = draft_context(preview, _full_bearing_composition(preview))
        if wind_enclosure_digest(plane, context, plane["properties"]["frame_analysis"]) != enclosure_sha256:
            fail("project wind declaration refers to a different roof, enclosure or support geometry")
        if domain_method is not None:
            from app.services.calculators.roof_load_review_scope import wind_enclosure_geometry
            from app.services.calculators.roof_wind_geometry_domain import METHOD, assess_dpt_gable_geometry

            declaration = wind_by_roof.get(plane["id"])
            if (domain_method != METHOD or not isinstance(declaration, dict)
                    or "ground_elevation_mm" not in declaration or "pressure_level" in declaration):
                fail("supported geometry method and explicit ground datum required")
            screened = assess_dpt_gable_geometry(
                wind_enclosure_geometry(plane, context, plane["properties"]["frame_analysis"]),
                ground_elevation_mm=declaration["ground_elevation_mm"],
            )
            if screened["status"] != "GEOMETRY_WITHIN_SCREEN":
                fail("selected Appendix B.1 geometry screen failed: " + ", ".join(screened["findings"]))
    candidate=deepcopy(profile)
    g=candidate["gravity_analysis"]
    g.pop("multiport_joint_stiffness_by_roof")
    sources=g["normal_pressure_transfer_by_roof"]
    if not roofs or len(roofs)!=len(sources) or set(sources)!=set(wind_by_roof) or set(sources)!={r["id"] for r in roofs}:
        fail("every actual roof requires project wind declaration")
    new_combos=None
    for plane in roofs:
        rid=plane["id"]
        source,combos=compile_project_wind_replacement(
            plane,sources[rid],seed["combinations"],wind_by_roof[rid],service_combinations)
        if new_combos is not None and new_combos!=combos:
            fail("same project combinations required across actual roofs")
        new_combos=combos
        # Validate actual zone geometry and signed load transfer, not merely
        # the syntax of a zone dictionary.
        raw=plane["properties"]["frame_analysis"]
        layout=validate_roof_structure_layout(plane)
        pressure_transfer(plane,layout,raw["section_fit"]["cuts"],source)
        sources[rid]=source
    g["combinations"]=new_combos
    validate_request(g["relative_deflection_diagnostics"],new_combos)
    def no_worker(_):
        fail("wind-only replacement altered physical receiver request")
    revised,changed=prepare_changed_receiver_profile(snapshot,profile,candidate,no_worker)
    if any(changed.values()) or revised["gravity_analysis"]["multiport_qualification_catalog"]!=[]:
        fail("wind-only replacement must preserve local matrices and carry no ratings")
    return revised
