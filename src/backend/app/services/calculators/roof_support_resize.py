"""Generate a narrow, physically rebuilt support family for candidate search.

No strength is scaled from a previous utilization. The existing geometry,
solver, component checks and independent qualification gates evaluate every
generated profile. Upper landing and complete assembly qualification remain
required, even if the trial fits the previously declared outer weld radius.
"""
from __future__ import annotations

import math
from copy import deepcopy
from typing import Any


def fail(message: str) -> None:
    raise ValueError("ROOF_SUPPORT_RESIZE: " + message)


def number(value: Any, label: str, lo: float, hi: float) -> float:
    if type(value) not in (float, int) or not math.isfinite(value) or not lo <= value <= hi:
        fail(label+" outside declared bounded resize family")
    return float(value)


def expand_support_variants(profiles: list[dict[str, Any]], variants: Any, budget: int) -> list[dict[str, Any]]:
    """Cross complete seed profiles with explicit dimension alternatives.

    Use only the existing centred square flush D10 plate, circular shaft,
    equal-leg full-ring weld and coupled plate/stack model. Recompute both
    fillet volumes and centroids; the solver recomputes shaft weight and
    stiffness and validates actual geometry. A variant must not enlarge the
    seed's nominal upper weld envelope or inherit a fixed rating selector.
    """
    if (not profiles or not isinstance(variants, list) or not variants
            or len(profiles)*len(variants) > budget):
        fail("nonempty bounded complete candidate expansion required")
    normalized = []
    names = set()
    fields = {"id", "diameter_mm", "upper_throat_mm", "lower_throat_mm",
              "plate_thickness_mm", "stud_grid_mm"}
    for row in variants:
        if not isinstance(row, dict) or set(row) != fields:
            fail("complete support dimensions required")
        identity = row["id"]
        if (not isinstance(identity, str) or not identity or len(identity) > 40
                or not all(c.isascii() and (c.isalnum() or c in "_-") for c in identity)
                or identity in names):
            fail("distinct bounded variant identities required")
        names.add(identity)
        normalized.append({
            "id": identity,
            "diameter_mm": number(row["diameter_mm"], "diameter", 20., 100.),
            "upper_throat_mm": number(row["upper_throat_mm"], "upper throat", 3., 15.),
            "lower_throat_mm": number(row["lower_throat_mm"], "lower throat", 3., 15.),
            "plate_thickness_mm": number(row["plate_thickness_mm"], "plate thickness", 10., 40.),
            "stud_grid_mm": number(row["stud_grid_mm"], "stud grid", 40., 150.),
        })
    result = []
    for seed in profiles:
        for dimensions in sorted(normalized, key=lambda row: row["id"]):
            p = deepcopy(seed)
            p["profile_id"] += "--" + dimensions["id"]
            g = p.get("gravity_analysis") or {}
            if ({"joint_assessments_by_roof", "contact_envelopes_by_column", "vertical_contact_ratings_by_column"} & g.keys()
                    or g.get("coupled_plate_contacts", {}).get("schema") != "scaffold.roof_coupled_plate_contacts/3"):
                fail("coupled stack and catalog-only independent rating selection required; no fixed rating inheritance")
            seats_by_roof = g.get("assembly_seats_by_roof") or {}
            links_by_roof = g.get("bearing_links_by_roof") or {}
            weights_by_roof = g.get("joint_self_weight_by_roof") or {}
            if (not isinstance(seats_by_roof, dict) or not isinstance(links_by_roof, dict)
                    or not isinstance(weights_by_roof, dict) or not seats_by_roof
                    or not seats_by_roof.keys() == links_by_roof.keys() == weights_by_roof.keys()):
                fail("complete matching fitted roof seat, shaft and weight inventories required")
            for rid, seats in seats_by_roof.items():
                links = links_by_roof[rid]
                weight = weights_by_roof[rid]
                if (not seats or seats.keys() != links.keys()
                        or weight.get("schema") != "scaffold.roof_joint_self_weight/2"):
                    fail("complete routed support weight source required")
                joints = {j["node_id"]: j for j in weight["joints"]}
                if len(joints) != len(weight["joints"]):
                    fail("ambiguous joint weight identity")
                for cid, seat in seats.items():
                    link = links[cid]
                    calc = seat.get("anchor_calculation") or {}
                    fit = seat.get("anchor_fit") or {}
                    raised = seat.get("schema") == "scaffold.roof_fitted_assembly_seat/4"
                    if (seat.get("schema") not in ("scaffold.roof_fitted_assembly_seat/3",
                                                  "scaffold.roof_fitted_assembly_seat/4")
                            or calc.get("schema") != "scaffold.roof_embedded_anchor_calculation/3"
                            or fit.get("stud_diameter_mm") != 10.
                            or link.get("schema") not in ("scaffold.roof_vertical_bearing_link/3",
                                                        "scaffold.roof_vertical_bearing_link/4")):
                        fail("only existing flush D10 plate and rated-method circular link family supported")
                    node = seat["plate_id"].split(":")[0]
                    if node not in joints:
                        fail("actual weight ledger for seat unavailable")
                    joint = joints[node]
                    old_d = link["diameter_mm"]
                    d = dimensions["diameter_mm"]
                    if raised and (not g.get("all_receiver_hubs_by_roof", {}).get(rid)
                                   or not p.get("frame_axis_lift_mm") or d>old_d):
                        fail("raised support requires actual solid receiver source and no diameter increase")
                    old_welds = link["strength_basis"]["welds"]
                    a_upper = dimensions["upper_throat_mm"]
                    old_a = old_welds["upper"]["throat_mm"]
                    if d/2+math.sqrt(2)*a_upper > old_d/2+math.sqrt(2)*old_a+1e-8:
                        fail("new upper weld exceeds seed nominal landing envelope")
                    top = seat["plate_top_corners_mm"]
                    t = dimensions["plate_thickness_mm"]
                    old_t = seat["embedded_plate_thickness_mm"]
                    # Preserve actual top, all tolerance offsets and anchored
                    # cage details. The downstream fit rechecks new dimensions.
                    seat["plate_bottom_corners_mm"] = [[x, y, z-t] for x, y, z in top]
                    seat["embedded_plate_thickness_mm"] = t
                    calc["plate_thickness_bounds_mm"] = [
                        t + (bound-old_t) for bound in calc["plate_thickness_bounds_mm"]]
                    fit["stud_grid_mm"] = [dimensions["stud_grid_mm"]]*2
                    centre = [math.fsum(p[i] for p in top)/len(top) for i in range(3)]
                    x, y, z = joint["point_mm"]
                    if [x, y] != centre[:2] or z <= centre[2]:
                        fail("centred actual vertical stem required")
                    for end, new_a in (("upper", a_upper), ("lower", dimensions["lower_throat_mm"])):
                        old_leg = math.sqrt(2)*old_welds[end]["throat_mm"]
                        leg = math.sqrt(2)*new_a
                        components = [r for r in joint["components"] if r["id"] == node+":proposed-stem-fillet-"+end]
                        if len(components) != 1:
                            fail("one actual nominal full-ring deposit per end required")
                        row = components[0]
                        expected_old = math.pi*old_leg**2*(old_d/2+old_leg/3)
                        old_z = z-old_leg/3 if end == "upper" else centre[2]+old_leg/3
                        if (not math.isclose(row["volume_mm3"], expected_old, rel_tol=1e-9)
                                or any(not math.isclose(a,b,rel_tol=0.,abs_tol=1e-6) for a,b in
                                       zip(row["centroid_mm"], [x,y,old_z], strict=True))
                                or row.get("load_application", {}).get("kind") != (
                                    "joint_axis" if end == "upper" else "bearing_contact")):
                            fail("seed fillet deposit geometry or load routing differs from supported family")
                        row["volume_mm3"] = math.pi*leg**2*(d/2+leg/3)
                        row["centroid_mm"] = [x,y,z-leg/3 if end == "upper" else centre[2]+leg/3]
                        row["material_basis_ref"] = "Nominal full-ring equal-leg deposit from resized candidate; unqualified"
                        old_welds[end]["throat_mm"] = new_a
                    link["diameter_mm"] = d
                    link["basis_ref"] = "Resized same-material circular shaft; actual assembly qualification required"
                    seat["embedded_plate_basis_ref"] = "Resized flush plate and stud grid; actual qualification required"
            result.append(p)
    return result

def lower_stack_variants(snapshot: dict[str, Any], profile: dict[str, Any],
                         sizes_mm: list[float], floor_footprints_mm: dict[str, Any],
                         budget: int) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Prepare bounded lower-column variants for the existing physical solver.

    The caller supplies the actual owning-floor polygons from the same design.
    This tests footprint containment, not openings, architecture clearance,
    RC cages or foundations. Returned sources are NEW trial snapshots; never
    mutate a frozen Run or silently accept an unverified design.
    """
    from shapely.geometry import Polygon, box

    from app.services.calculators.roof_framing_draft import propose_roof_framing
    from app.services.calculators.roof_multiport_reanalysis import (
        rebind_lower_stack_resize,
    )

    if (not isinstance(sizes_mm, list) or not 1 <= len(sizes_mm) <= min(budget, 8)
            or not isinstance(floor_footprints_mm, dict)):
        fail("bounded lower-column alternatives and actual floor geometry required")
    sizes = [number(v, "column width", 100., 1200.) for v in sizes_mm]
    if len(set(sizes)) != len(sizes):
        fail("distinct lower-column widths required")
    seed = deepcopy(profile)
    g = seed.get("gravity_analysis") or {}
    matrix_map = g.pop("multiport_joint_stiffness_by_roof", None)
    qualification_catalog = g.pop("multiport_qualification_catalog", None)
    if not isinstance(matrix_map, dict) or not matrix_map:
        fail("complete prior physical port matrices required")
    prior = propose_roof_framing(snapshot, seed)
    roofs = {r["id"]: r["properties"]["frame_analysis"]
             for r in prior["ancillary_geometry"]["roof_planes"]}
    if set(roofs) != set(matrix_map):
        fail("one matching local matrix source per actual roof required")
    lower: dict[str, dict[str, Any]] = {}
    upper: set[str] = set()
    for raw in roofs.values():
        coupling = raw.get("coupled_plate_contacts", {})
        if coupling.get("schema") != "scaffold.roof_coupled_plate_contacts/3":
            fail("actual aligned coupled stacks required")
        for chain in coupling["column_stacks"].values():
            if len(chain) < 2:
                fail("existing lower column required")
            upper.add(chain[0]["column_id"])
            for row in chain[1:]:
                identity = row["column_id"]
                if identity in lower and lower[identity] != row:
                    fail("inconsistent shared lower column")
                lower[identity] = row
    if not lower or set(lower) & upper:
        fail("resize cannot change another roof's upper column")
    original_columns = snapshot["ancillary_geometry"]["columns"]
    if len({c["id"] for c in original_columns}) != len(original_columns):
        fail("ambiguous actual column inventory")
    if not set(lower) <= {c["id"] for c in original_columns}:
        fail("missing actual lower column")
    polygons = {}
    for fid in {c["floor_id"] for c in lower.values()}:
        if fid not in floor_footprints_mm:
            fail("actual owning floor polygon missing")
        try:
            shape = Polygon(floor_footprints_mm[fid])
        except (ValueError, TypeError) as exc:
            raise ValueError("ROOF_SUPPORT_RESIZE: invalid owning floor polygon") from exc
        if not shape.is_valid or shape.is_empty or not math.isfinite(shape.area) or shape.area <= 0.:
            fail("finite valid owning floor polygon required")
        polygons[fid] = shape
    result = []
    for width in sorted(sizes):
        trial, candidate = deepcopy(snapshot), deepcopy(seed)
        candidate["profile_id"] += f"--LOWER-RC-{width:g}"
        changed = False
        for col in trial["ancillary_geometry"]["columns"]:
            if col["id"] not in lower:
                continue
            original = lower[col["id"]]
            if width < original["width_mm"]:
                fail("lower-column trial may not reduce existing section")
            x, y = col["x_m"]*1000., col["y_m"]*1000.
            half = width/2.
            if not polygons[col["floor_id"]].covers(box(x-half, y-half, x+half, y+half)):
                fail("resized lower column outside actual owning floor: "+col["id"])
            changed |= width != original["width_mm"]
            col["section_width_m"] = col["section_depth_m"] = width/1000.
        if not changed:
            fail("trial must resize actual lower columns")
        rebuilt = propose_roof_framing(trial, candidate)
        new = {r["id"]: r["properties"]["frame_analysis"]
               for r in rebuilt["ancillary_geometry"]["roof_planes"]}
        if set(new) != set(roofs):
            fail("resized source changed actual roof inventory")
        candidate["gravity_analysis"]["multiport_joint_stiffness_by_roof"] = {
            rid: rebind_lower_stack_resize(roofs[rid], new[rid], matrix_map[rid])
            for rid in sorted(roofs)
        }
        if qualification_catalog is not None:
            candidate["gravity_analysis"]["multiport_qualification_catalog"] = deepcopy(qualification_catalog)
        result.append((trial, candidate))
    return result

def validate_shell_options(profiles: list[dict[str, Any]], options: Any, budget: int) -> None:
    """Validate the bounded physical shell family, not the external FE results."""
    if (len(profiles) != 1 or not isinstance(options, list) or not 1 <= len(options) < min(budget, 8)
            or not profiles[0].get("gravity_analysis", {}).get("multiport_joint_stiffness_by_roof")):
        fail("one physical seed and bounded shell resize options required")
    ids = set()
    for row in options:
        if not isinstance(row, dict) or set(row) != {"id","sizes_by_roof","replacement_matrices_by_roof"}:
            fail("explicit shell option, thicknesses and new local matrix sources required")
        identity = row["id"]
        if (not isinstance(identity, str) or not 1 <= len(identity) <= 64
                or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._" for c in identity)
                or identity in ids):
            fail("distinct bounded shell option identity required")
        ids.add(identity)
        sizes, replacements = row["sizes_by_roof"], row["replacement_matrices_by_roof"]
        if (not isinstance(sizes, dict) or not sizes or not isinstance(replacements, dict)
                or set(sizes) != set(replacements)):
            fail("new matrix inventory required for exactly the resized roofs")
        count = 0
        for rid, by_node in sizes.items():
            if (not isinstance(rid,str) or not rid or not isinstance(by_node,dict) or not by_node
                    or any(not isinstance(n,str) or not n for n in by_node)):
                fail("actual roof and node identities required")
            for t in by_node.values():
                number(t,"shell thickness",6.,30.)
            count += len(by_node)
            r = replacements[rid]
            if (not isinstance(r,dict) or set(r)!={"schema","physical_source_sha256","rows"}
                    or r["schema"]!="scaffold.roof_shell_matrix_replacement/1"
                    or not isinstance(r["rows"],list) or len(r["rows"])!=len(by_node)
                    or any(not isinstance(v,dict) for v in r["rows"])):
                fail("exact changed-body matrix inventory required")
        if not 1 <= count <= 16:
            fail("bounded shell resize inventory required")


def expand_shell_variants(snapshot: dict[str, Any], profiles: list[dict[str, Any]],
                          options: Any, budget: int) -> list[dict[str, Any]]:
    """Create physical candidates, bind fresh local matrices, then let search solve.

    The matrix producer is external to this bounded geometry expansion; no
    scaled stiffness, stale global actions or invented rating is accepted.
    """
    from app.services.calculators.roof_framing_draft import propose_roof_framing
    from app.services.calculators.roof_multiport_reanalysis import (
        bind_resized_shell_matrices,
        physical_source_digest,
    )
    from app.services.calculators.roof_receiver_geometry import resize_receiver_shells

    validate_shell_options(profiles,options,budget)
    seed=deepcopy(profiles[0])
    def frames(p):
        return {r["id"]:r["properties"]["frame_analysis"] for r in p["ancillary_geometry"]["roof_planes"]}

    prior=frames(propose_roof_framing(snapshot,seed))
    g=seed["gravity_analysis"]
    old_matrices=g["multiport_joint_stiffness_by_roof"]
    if set(prior)!=set(old_matrices) or any(
            old_matrices[rid]["physical_source_sha256"]!=physical_source_digest(prior[rid]) for rid in prior):
        fail("exact original physical roof matrix inventory required")
    result=[seed]
    for option in sorted(options,key=lambda r:r["id"]):
        sizes=option["sizes_by_roof"]
        trial=resize_receiver_shells(seed,sizes)
        trial["profile_id"] += "--SHELL-"+option["id"]
        new=frames(propose_roof_framing(snapshot,trial))
        if set(new)!=set(prior):
            fail("shell resize changed actual roof inventory")
        rebound={}
        for rid in sorted(prior):
            if rid in sizes:
                rebound[rid]=bind_resized_shell_matrices(
                    prior[rid],new[rid],old_matrices[rid],option["replacement_matrices_by_roof"][rid])
            else:
                if physical_source_digest(prior[rid])!=physical_source_digest(new[rid]):
                    fail("unresized roof physical inputs changed")
                rebound[rid]=deepcopy(old_matrices[rid])
        trial["gravity_analysis"]["multiport_joint_stiffness_by_roof"]=rebound
        if "multiport_qualification_catalog" in g:
            trial["gravity_analysis"]["multiport_qualification_catalog"]=deepcopy(g["multiport_qualification_catalog"])
        result.append(trial)
    return result

def prepare_contact_grid_resize(snapshot, seed, reports, grid_catalog_mm):
    """Target only failed actual edge/concrete contacts in the existing family.

    The local fixed-action calculation only proposes a next geometry. The
    caller must run the existing whole-frame solver again before acceptance.
    No assembly rating, demand, contact result or support motion is inherited.
    """
    from app.services.calculators.roof_contact_qualification import component_shortfalls
    from app.services.calculators.roof_embedded_anchor_contact import (
        anchor_calculation_basis,
        assess_anchor_contact,
    )
    from app.services.calculators.roof_embedded_anchor_fit import (
        assess_embedded_anchor_fit,
    )
    from app.services.calculators.roof_framing_draft import propose_roof_framing
    from app.services.calculators.roof_multiport_reanalysis import digest
    from app.services.calculators.roof_shell_matrix_producer import (
        prepare_changed_receiver_profile,
    )

    if (not isinstance(grid_catalog_mm,list) or not 1<=len(grid_catalog_mm)<=8
            or any(type(x) not in (int,float) or not math.isfinite(x)
                   or not 66.<=x<=120. for x in grid_catalog_mm)
            or len(set(grid_catalog_mm))!=len(grid_catalog_mm)):
        fail("bounded distinct D10 grid catalog required")
    proposal=propose_roof_framing(snapshot,seed)
    roofs={p["id"]:p["properties"]["frame_analysis"] for p in
           proposal["ancillary_geometry"]["roof_planes"]}
    if not roofs or set(roofs)!=set(reports):
        fail("actual matching solved roof inventory required")
    candidate=deepcopy(seed)
    g=candidate["gravity_analysis"]
    if not g.pop("multiport_joint_stiffness_by_roof",None) or g.pop("multiport_qualification_catalog",None)!=[]:
        fail("unrated physical seed required")
    decisions={}
    for rid,raw in sorted(roofs.items()):
        report=reports[rid]
        if report["source_sha256"]!=digest(raw):
            fail("contact resize must use current actual frame source")
        physical=report["multiport_reanalysis"]
        if physical["source_sha256"]!=digest(raw["multiport_joint_stiffness"]):
            fail("contact resize must use actual physical response")
        checks=physical["contact_checks"]
        actions=physical["contact_demands"]
        bearings=report["bearing_nodes"]
        if not checks or not set(checks)==set(actions)==set(bearings):
            fail("complete actual contact inventory required")
        combos=raw["load_combinations"]
        seats=g["assembly_seats_by_roof"][rid]
        links=g["bearing_links_by_roof"][rid]
        factors={k:v.get(raw["joint_self_weight"]["case"],0.) for k,v in combos.items()}
        for bid,old in sorted(checks.items()):
            if set(old["cases"])!=set(combos) or set(actions[bid])!=set(combos):
                fail("complete actual simultaneous case inventory required")
            failed={case:component_shortfalls(old,case) for case in sorted(combos)}
            failed={case:reasons for case,reasons in failed.items() if reasons}
            if not failed:
                continue
            if any(set(v)-{"concrete","edge_tolerance"} for v in failed.values()):
                fail("grid-only resize outside governing failure mode family")
            cid=bearings[bid]["column_id"]
            seat=seats[cid]
            layout=seat["anchor_fit"]
            basis=old["basis"]
            if (layout["stud_diameter_mm"]!=10. or layout["stud_grid_mm"][0]!=layout["stud_grid_mm"][1]
                    or basis["declaration"]!=seat["anchor_calculation"]
                    or basis["schema"]!="scaffold.roof_embedded_anchor_calculation_basis/3"
                    or "edge_tolerance_geometry" not in basis or "splitting_reinforcement_geometry" not in basis):
                fail("actual centred four-stud flexible plate source required")
            prior_grid=layout["stud_grid_mm"][0]
            selected=None
            attempts=[]
            for grid in sorted(grid_catalog_mm):
                if grid<=prior_grid:
                    continue
                new_layout=deepcopy(layout)
                new_layout["stud_grid_mm"]=[float(grid)]*2
                try:
                    fit=assess_embedded_anchor_fit(new_layout,column_mm=basis["column_mm"],
                                                   plate_mm=basis["plate_mm"])
                    new_basis=anchor_calculation_basis(seat["anchor_calculation"],fit,new_layout)
                    if not new_basis["splitting_reinforcement_geometry"]["within_geometry_bounds"]:
                        raise ValueError("actual U-bar fit shortfall")
                    local=assess_anchor_contact(new_basis,fit,actions[bid],bearing_link=links[cid],weight_factors=factors)
                    gaps={c:component_shortfalls(local,c) for c in sorted(combos)}
                    gaps={c:v for c,v in gaps.items() if v}
                    attempts.append({"grid_mm":grid,"shortfalls":gaps,"max_edge_interaction":max(
                        v["edge_tolerance_check"]["interaction_with_nominal_cone_pullout_pryout"]
                        for v in local["cases"].values())})
                    if not gaps:
                        selected=new_layout
                        break
                except ValueError as e:
                    attempts.append({"grid_mm":grid,"rejected":str(e)})
            if selected is None:
                return {"status":"bounded_grid_family_exhausted","decisions":decisions,
                        "blocking_bearing":bid,"attempts":attempts,"profile":None}
            seat["anchor_fit"]=selected
            decisions[bid]={"column_id":cid,"prior_grid_mm":prior_grid,
                            "selected_grid_mm":selected["stud_grid_mm"][0],
                            "original_shortfalls":failed,"fixed_action_trials":attempts}
    if not decisions:
        return {"status":"no_grid_resize_required","decisions":{},"profile":None}
    candidate["profile_id"]+="--CONTACT-GRID-"+digest(decisions)[:12]
    def no_worker(request):
        fail("grid-only revision altered local roof receiver geometry")
    revised,changed=prepare_changed_receiver_profile(snapshot,seed,candidate,no_worker)
    if any(changed.values()):
        fail("grid-only revision must retain identical local receiver requests")
    return {"status":"new_candidate_requires_global_reanalysis","decisions":decisions,
            "profile":revised,"changed_receiver_matrices":changed}

def prepare_upper_contact_width(snapshot, seed, width_mm, floor_footprints_mm):
    """One bounded wider-head candidate with unchanged roof and column axes.

    Only actual square upper column sections and the matching minimum cage
    diameter may change. The source is not a locked Run. Footprint containment
    is necessary but does not establish architectural clearance or foundation
    adequacy. Reuse local roof matrices only after exact request comparison.
    The caller must globally solve every candidate; no old forces or ratings.
    """
    from shapely.geometry import Polygon, box
    from app.services.calculators.roof_framing_draft import propose_roof_framing
    from app.services.calculators.roof_shell_matrix_producer import prepare_changed_receiver_profile

    width=number(width_mm,"upper column width",100.,1000.)
    trial,candidate=deepcopy(snapshot),deepcopy(seed)
    g=candidate["gravity_analysis"]
    if not g.pop("multiport_joint_stiffness_by_roof",None) or g.pop("multiport_qualification_catalog",None)!=[]:
        fail("unrated physical candidate required")
    prior=propose_roof_framing(snapshot,seed)
    roofs={r["id"]:r for r in prior["ancillary_geometry"]["roof_planes"]}
    if not roofs:
        fail("actual roof inventory required")
    upper={}
    for roof in roofs.values():
        raw=roof["properties"]["frame_analysis"]
        c=raw.get("coupled_plate_contacts",{})
        if c.get("schema")!="scaffold.roof_coupled_plate_contacts/3":
            fail("actual coupled stacks required")
        for chain in c["column_stacks"].values():
            if len(chain)<2 or chain[0]["column_id"] in upper:
                fail("unique actual upper columns required")
            row=chain[0]
            upper[row["column_id"]]=row
    columns=trial["ancillary_geometry"]["columns"]
    if len({c["id"] for c in columns})!=len(columns) or not set(upper)<={c["id"] for c in columns}:
        fail("complete actual column inventory required")
    for col in columns:
        if col["id"] not in upper:
            continue
        row=upper[col["id"]]
        if (width<=row["width_mm"] or row["width_mm"]!=row["depth_mm"]
                or col["floor_id"]!=row["floor_id"]):
            fail("strictly wider actual square upper section required")
        try:
            polygon=Polygon(floor_footprints_mm[col["floor_id"]])
        except (KeyError,ValueError,TypeError) as exc:
            raise ValueError("ROOF_SUPPORT_RESIZE: actual owning-floor polygon required") from exc
        x,y=col["x_m"]*1000.,col["y_m"]*1000.
        half=width/2.
        if not polygon.is_valid or polygon.is_empty or not polygon.covers(box(x-half,y-half,x+half,y+half)):
            fail("wider upper column outside actual owning floor")
        col["section_width_m"]=col["section_depth_m"]=width/1000.
    for rid,seats in g["assembly_seats_by_roof"].items():
        if rid not in roofs:
            fail("unknown actual roof")
        for cid,seat in seats.items():
            if cid not in upper:
                fail("unknown actual upper column")
            cage=seat["anchor_fit"]["cage"]
            # Existing four-bar family; EC2 9.5.2 minimum 0.002 Ac.
            # The separate actual RC cage calculation also checks axial demand.
            d=next((d for d in (12.,16.,20.,25.,32.) if d>=cage["longitudinal_diameter_mm"]
                    and math.pi*d*d>=.002*width*width),None)
            if d is None:
                fail("upper cage catalog exhausted")
            cage["longitudinal_diameter_mm"]=d
            cage["reinforcement_basis_ref"]="Proposed four-bar cage after upper section resize; full RC design pending"
    candidate["profile_id"]+=f"--UPPER-RC-{width:g}"
    def no_worker(request):
        fail("upper column resize changed local steel receiver; rebuild required")
    result,changed=prepare_changed_receiver_profile(snapshot,seed,candidate,no_worker,revised_snapshot=trial)
    if any(changed.values()):
        fail("upper column resize must retain exact local receiver geometry")
    after=propose_roof_framing(trial,result)
    for r in after["ancillary_geometry"]["roof_planes"]:
        old=roofs[r["id"]]["properties"]
        new=r["properties"]
        if old["solved_geometry"]!=new["solved_geometry"]:
            fail("roof geometry changed during column resize")
        for key in ("load_cases","load_combinations","roof_normal_pressure_transfer"):
            if old["frame_analysis"][key]!=new["frame_analysis"][key]:
                fail("load source changed during upper column resize")
    return trial,result

def prepare_contact_embedment(snapshot, seed, hef_mm):
    """New same-head D10 geometry with the original comparison spring law.

    This is an explicit conditional numerical design candidate, NOT an ETA
    product selection or independent stiffness/anchorage qualification.
    Recompute effective-depth-dependent properties, preserve plate, cage,
    all tolerances, roof geometry and load combinations. Use the canonical
    global frame solve before any candidate can be accepted.
    """
    from app.services.calculators.roof_framing_draft import propose_roof_framing
    from app.services.calculators.roof_shell_matrix_producer import prepare_changed_receiver_profile

    hef=number(hef_mm,"nominal embedment",100.,240.)
    candidate=deepcopy(seed)
    g=candidate["gravity_analysis"]
    if not g.pop("multiport_joint_stiffness_by_roof",None):
        fail("unrated actual physical seed required")
    catalog=g.pop("multiport_qualification_catalog",None)
    if catalog != []:
        from app.services.calculators.roof_multiport_qualification import portable_load_catalog

        try:
            portable_load_catalog(catalog)
        except ValueError as exc:
            raise ValueError("ROOF_SUPPORT_RESIZE: load-only review catalog required") from exc
    seats=g.get("assembly_seats_by_roof",{})
    if not seats:
        fail("actual embedded plate inventory required")
    for by_col in seats.values():
        for seat in by_col.values():
            fit=seat["anchor_fit"]
            calc=seat["anchor_calculation"]
            fp=calc["flexible_plate"]
            if (fit["stud_diameter_mm"]!=10. or calc["concrete_fck_mpa"]!=25.
                    or calc["schema"]!="scaffold.roof_embedded_anchor_calculation/3"
                    or "splitting_reinforcement" not in calc):
                fail("existing C25/30 D10 flexible plate family required")
            old=fit["total_depth_mm"]-calc["head_thickness_mm"]
            if hef<=old or hef+calc["head_thickness_bounds_mm"][1]+fit["tolerances_mm"]["total_depth"]>=calc["splitting_reinforcement"]["load_transfer_end_depth_mm"]:
                fail("increased depth must precede declared U-bar load-transfer end")
            ea=calc["anchor_E_mpa"]*math.pi*fit["stud_diameter_mm"]**2/4.
            ec=calc["concrete_E_mpa"]
            prior=(ea/old,ea/(2.6*old),ec/old)
            keys=("anchor_axial_n_mm","anchor_shear_n_mm","concrete_normal_n_mm3")
            if any(not math.isclose(fp[k],v,rel_tol=1e-10) for k,v in zip(keys,prior,strict=True)):
                fail("prior spring law does not match bounded E/L comparison")
            fit["total_depth_mm"]=hef+calc["head_thickness_mm"]
            fit["detail_ref"]="Proposed deeper D10 headed-stud comparison; no product assignment"
            for k,v in zip(keys,(ea/hef,ea/(2.6*hef),ec/hef),strict=True):
                fp[k]=v
            fp["basis_ref"]=f"Nominal elastic comparison E/L springs, hef {hef:g} mm; not validated product stiffness"
            calc["basis_ref"]="Conditional deeper D10 headed-stud comparison, cracked C25/30; no product assignment"
    candidate["profile_id"]+=f"--HEF-{hef:g}"
    def no_worker(request):
        fail("embedment-only revision changed local roof receiver")
    revised,changed=prepare_changed_receiver_profile(snapshot,seed,candidate,no_worker)
    if any(changed.values()):
        fail("embedment-only revision must retain exact local receiver requests")
    old=propose_roof_framing(snapshot,seed)["ancillary_geometry"]["roof_planes"]
    new=propose_roof_framing(snapshot,revised)["ancillary_geometry"]["roof_planes"]
    a={r["id"]:r["properties"]["frame_analysis"] for r in old}
    b={r["id"]:r["properties"]["frame_analysis"] for r in new}
    if set(a)!=set(b) or any(a[rid][key]!=b[rid][key] for rid in a
            for key in ("load_cases","load_combinations","roof_normal_pressure_transfer","coupled_plate_contacts")):
        fail("embedment change altered roof load or column stack source")
    return revised

def prepare_contact_mesh_refinement(snapshot, seed, fine_level):
    """Refine both plate mesh levels while holding the physical design fixed.

    Local roof receiver matrices depend on steel receiver geometry, not the
    numerical plate mesh. Reuse them only through the exact request binder.
    The complete coupled frame must be recomputed on the new plate mesh.
    No contact stiffness law, design load, or capacity is qualified by this
    numerical refinement.
    """
    from app.services.calculators.roof_embedded_plate_fem import validate_plate_basis
    from app.services.calculators.roof_framing_draft import propose_roof_framing
    from app.services.calculators.roof_shell_matrix_producer import prepare_changed_receiver_profile
    from app.services.calculators.roof_multiport_qualification import portable_load_catalog

    candidate=deepcopy(seed)
    g=candidate["gravity_analysis"]
    if not g.pop("multiport_joint_stiffness_by_roof",None):
        fail("actual physical receiver matrices required")
    catalog=g.pop("multiport_qualification_catalog",None)
    portable_load_catalog(catalog)
    seats=g.get("assembly_seats_by_roof",{})
    if not seats or any(not rows for rows in seats.values()):
        fail("complete actual embedded plate inventory required")
    for rows in seats.values():
        for seat in rows.values():
            basis=seat["anchor_calculation"]["flexible_plate"]
            validate_plate_basis(basis)
            previous=deepcopy(basis["mesh_levels"])
            basis["mesh_levels"]=[previous[1],deepcopy(fine_level)]
            validate_plate_basis(basis)
    candidate["profile_id"]+=f"--PLATE-MESH-{fine_level[0]}-{fine_level[1]}"

    def no_worker(request):
        fail("plate refinement changed local receiver geometry")

    revised,changed=prepare_changed_receiver_profile(snapshot,seed,candidate,no_worker)
    if any(changed.values()):
        fail("plate refinement must retain exact local receiver requests")
    old=propose_roof_framing(snapshot,seed)["ancillary_geometry"]["roof_planes"]
    new=propose_roof_framing(snapshot,revised)["ancillary_geometry"]["roof_planes"]
    a={r["id"]:r["properties"]["frame_analysis"] for r in old}
    b={r["id"]:r["properties"]["frame_analysis"] for r in new}
    if not a or set(a)!=set(b):
        fail("actual roof inventory changed")
    for rid,raw in a.items():
        for key in ("load_cases","load_combinations","roof_normal_pressure_transfer",
                    "members","connection_end_details","coupled_plate_contacts",
                    "joint_self_weight","physical_member_self_weight"):
            if raw[key]!=b[rid][key]:
                fail("plate refinement changed physical design or load source: "+key)
        if raw["multiport_joint_stiffness"]["rows"]!=b[rid]["multiport_joint_stiffness"]["rows"]:
            fail("local roof receiver matrices changed")
    return revised
