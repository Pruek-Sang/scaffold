"""Prepare replayable shell resize searches using an explicitly supplied FEM worker.

The worker is an offline numerical producer, not an approval authority. Freeze
its actual matrix output into the existing canonical search declaration. The
normal solver independently checks the resized geometry and matrix binding.
No mesh library is required by the backend at runtime or for saved replay.
"""
from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from typing import Any, NoReturn

import numpy as np

from app.services.calculators.roof_multiport_reanalysis import (
    SCHEMA,
    bind_resized_shell_matrices,
    physical_source_digest,
    validate_port,
)
from app.services.calculators.roof_receiver_geometry import (
    resize_receiver_shells,
    shell_geometry,
)


def fail(message: str) -> NoReturn:
    raise ValueError("ROOF_SHELL_MATRIX_PRODUCER: "+message)


def shell_request(raw: dict[str, Any], old_row: dict[str, Any],
                  node_id: str) -> dict[str, Any]:
    """Create the local CSG and real port data; never pass old K/gravity to worker."""
    return _receiver_request(raw, old_row, node_id)


def _receiver_request(raw: dict[str, Any], datum_row: dict[str, Any], node_id: str,
                      solid: dict[str, Any] | None = None,
                      shaft: dict[str, Any] | None = None) -> dict[str, Any]:
    old_row = datum_row
    row = raw["all_receiver_hubs"]["by_node"][node_id]
    origin = np.asarray(row["point_mm"], dtype=float)
    faces = {r["member_id"]: r for r in row["receiving_faces"]}
    names = old_row["port_names"]
    expected_names = {node_id+":"+m for m in faces}
    if solid is not None:
        expected_names.add(node_id+":SHAFT")
    if ((solid is None) != (shaft is None)
            or old_row["node_id"] != node_id or len(faces) != len(row["receiving_faces"])
            or set(names) != expected_names or len(set(names)) != len(names)):
        fail("actual shell or solid head and its complete fitted ends are required")
    positions = dict(zip(names, old_row["points_mm"], strict=True))
    details = {(tuple(d["point_mm"]), d["member_id"]): d for d in raw["connection_end_details"]}
    if len(details) != len(raw["connection_end_details"]):
        fail("ambiguous end detail")
    vertices = np.unique(np.vstack([f["corners_mm"] for f in faces.values()]), axis=0)
    if solid is None:
        volume, centroid, planes = shell_geometry(vertices-origin, row["wall_thickness_mm"])
    else:
        if solid.get("faceted_corner_relief_mm") or not np.allclose(solid["point_mm"], origin, rtol=0., atol=1e-6):
            fail("only actual unrelieved rectangular solid pocket supported")
        vertices = np.asarray(solid["outer_vertices_mm"])
        volume = solid["net_hub_volume_mm3"]
        centroid = np.asarray(solid["net_hub_centroid_mm"])-origin
        planes = np.asarray(solid["outer_planes_local"])
    ledger = [j for j in raw["joint_self_weight"]["joints"] if j["node_id"] == node_id]
    if len(ledger) != 1:
        fail("exact actual body mass inventory required")
    mass = [c for c in ledger[0]["components"] if c["id"] == node_id+":net-miter-hub"]
    if len(mass) != 1:
        fail("exact actual net shell mass required")
    mass = mass[0]
    if (not np.isclose(mass["volume_mm3"], volume, rtol=1e-9, atol=0.)
            or not np.allclose(mass["centroid_mm"], origin+centroid, rtol=0., atol=1e-6)):
        fail("actual shell mass or centroid differs")
    member_sources = {m["member_id"]: m for m in raw["members"]}
    material = {(member_sources[m]["material"], member_sources[m]["E_mpa"],
                 member_sources[m]["nu"]) for m in faces}
    if len(material) != 1:
        fail("one explicit nominal elastic material per shell required")
    grade, modulus, poisson = next(iter(material))
    ports = []
    for name in names:
        if name.endswith(":SHAFT"):
            if shaft is None or not np.allclose(positions[name], origin, rtol=0., atol=1e-6):
                fail("actual shaft port differs from solid pocket datum")
            ports.append({"name": name, "face_mm": deepcopy(positions[name]),
                          "shaft_radius_mm": shaft["diameter_mm"]/2.,
                          "shaft_throat_mm": shaft["strength_basis"]["welds"]["upper"]["throat_mm"]})
            continue
        mid = name.split(":", 1)[1]
        detail = details[tuple(origin), mid]
        p = positions[name]
        if not np.allclose(p, np.mean(faces[mid]["corners_mm"], axis=0), rtol=0., atol=1e-6):
            fail("canonical port position differs from actual receiving face")
        ports.append({"name": name, "face_mm": deepcopy(p),
                      "toward_mm": deepcopy(detail["toward_mm"]), "detail": deepcopy(detail)})
    return {"schema": "scaffold.roof_shell_fem_request/1" if solid is None else "scaffold.roof_solid_fem_request/1",
            **({"recess_half_width_mm": solid["recess_half_width_mm"],
                "recess_half_depth_mm": solid["recess_half_depth_mm"]} if solid is not None else {}),
            "physical_source_sha256": physical_source_digest(raw),
            "node_id": node_id, "point_mm": origin.tolist(),
            "outer_vertices_mm": vertices.tolist(), "outer_planes_local": planes.tolist(),
            "thickness_mm": row["wall_thickness_mm"], "volume_mm3": volume,
            "centroid_mm": (origin+centroid).tolist(), "density_kn_m3": mass["density_kn_m3"],
            "material": grade, "E_mpa": modulus, "nu": poisson, "ports": ports,
            "mesh_size_mm": old_row["mesh_size_mm"]}


def prepare_shell_search(snapshot: dict[str, Any], declaration: dict[str, Any],
                         thickness_options: list[dict[str, Any]],
                         worker: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
    """Automatically produce changed-shell matrices and freeze the search input.

    Existing unchanged body matrices are retained only by the original strict
    binder. Each option is independently generated from the same seed. No
    old K or gravity enters the worker, and neither input is mutated.
    """
    from app.services.calculators.roof_framing_draft import propose_roof_framing
    from app.services.calculators.roof_framing_search import (
        ASSEMBLY_SCHEMA,
        MAX_CANDIDATES,
        validate_search_declaration,
    )
    from app.services.calculators.roof_support_resize import validate_shell_options

    seed_declaration = validate_search_declaration(declaration)
    profiles = seed_declaration["candidate_profiles"]
    if (seed_declaration["schema"] != ASSEMBLY_SCHEMA or len(profiles) != 1
            or {"shell_resize_options", "corner_relief_options_mm"} & seed_declaration.keys()
            or not isinstance(thickness_options, list) or not 1 <= len(thickness_options) < MAX_CANDIDATES):
        fail("one assembly seed and a bounded new shell option family required")
    # Validate names, sizes and exact inventory before any expensive work.
    proposed = []
    for option in thickness_options:
        if not isinstance(option, dict) or set(option) != {"id", "sizes_by_roof"}:
            fail("each option must contain only id and actual shell sizes")
        sizes = option["sizes_by_roof"]
        if not isinstance(sizes, dict) or not sizes or any(not isinstance(v, dict) for v in sizes.values()):
            fail("actual shell sizes required")
        # Placeholder metadata used solely for existing option-shape validation.
        proposed.append({**deepcopy(option), "replacement_matrices_by_roof": {
            rid: {"schema": "scaffold.roof_shell_matrix_replacement/1",
                  "physical_source_sha256": "", "rows": [{} for _ in rows]}
            for rid, rows in sizes.items()}})
    validate_shell_options(profiles, proposed, MAX_CANDIDATES)
    seed = profiles[0]

    def frames(profile):
        p = propose_roof_framing(snapshot, profile)
        return {r["id"]: r["properties"]["frame_analysis"]
                for r in p["ancillary_geometry"]["roof_planes"]}

    before = frames(seed)
    matrices = seed["gravity_analysis"]["multiport_joint_stiffness_by_roof"]
    if set(before) != set(matrices) or any(
            matrices[rid]["physical_source_sha256"] != physical_source_digest(raw)
            for rid, raw in before.items()):
        fail("stale seed physical matrix binding")
    for option in proposed:
        sizes = option["sizes_by_roof"]
        trial = resize_receiver_shells(seed, sizes)
        trial["profile_id"] += "--SHELL-"+option["id"]
        after = frames(trial)
        if set(after) != set(before):
            fail("resized physical roof inventory changed")
        for rid in sorted(after):
            if rid not in sizes:
                if physical_source_digest(before[rid]) != physical_source_digest(after[rid]):
                    fail("unresized roof changed")
                continue
            old_rows = {r["node_id"]: r for r in matrices[rid]["rows"]}
            rows = []
            for nid in sorted(sizes[rid]):
                request = shell_request(after[rid], old_rows[nid], nid)
                new_row = worker(request)
                if not isinstance(new_row, dict) or new_row.get("node_id") != nid:
                    fail("worker returned wrong local matrix identity")
                rows.append(new_row)
            replacement = {"schema": "scaffold.roof_shell_matrix_replacement/1",
                           "physical_source_sha256": physical_source_digest(after[rid]),
                           "rows": rows}
            bind_resized_shell_matrices(before[rid], after[rid], matrices[rid], replacement)
            option["replacement_matrices_by_roof"][rid] = replacement
    result = {**deepcopy(seed_declaration), "shell_resize_options": proposed}
    return validate_search_declaration(result)

def receiver_requests(roof: dict[str, Any], *, mesh_size_mm: float = 40.) -> list[dict[str, Any]]:
    """Build every actual receiver packet without any previous matrix or force.

    This is the bounded raised rectangular solid-head / shell family. Reuse
    the real geometric validators and fitted-end datum calculator rather than
    interpreting arbitrary polygons as joints.
    """
    from app.services.calculators.roof_bearing_hub_refit import validate_refitted_hubs
    from app.services.calculators.roof_fitted_joints import fitted_end
    from app.services.calculators.roof_receiver_geometry import verify_receivers
    from app.services.generators.roof_structure_model import (
        validate_roof_structure_layout,
    )

    if type(mesh_size_mm) not in (int, float) or not 5. <= mesh_size_mm <= 80.:
        fail("bounded mesh size required")
    props = roof["properties"]
    raw = props["frame_analysis"]
    plane = {**roof, "vertices": [p[:2] for p in props["solved_geometry"]["boundary_mm"]]}
    layout = validate_roof_structure_layout(plane)
    if layout is None:
        fail("complete actual member geometry required")
    solid_report = validate_refitted_hubs(plane, layout, raw)
    verify_receivers(plane, layout, raw, solid_report)
    solids = {row["node_id"]: row for row in solid_report["hubs"]}
    bearing_rows = {b["assembly_seat"]["plate_id"].split(":")[0]: b
                    for b in props["structure_bearings"]["bearings"]}
    if set(solids) != set(bearing_rows):
        fail("solid head inventory differs from actual bearing seats")
    shafts = {r["bearing_id"]: r["bearing_link"] for r in raw["supports"]}
    members = {m.id: m for m in layout.members}
    requests = []
    for nid, body in sorted(raw["all_receiver_hubs"]["by_node"].items()):
        origin = tuple(body["point_mm"])
        datums = {}
        for face in sorted(body["receiving_faces"], key=lambda f: f["member_id"]):
            mid = face["member_id"]
            member = members[mid]
            toward = member.end_mm if face["end"] == "start" else member.start_mm
            port = fitted_end(member, raw["section_fit"]["cuts"][mid], origin, toward, {})
            datums[nid+":"+mid] = port["face_mm"]
        shaft = None
        solid = solids.get(nid)
        if solid is not None:
            bearing = bearing_rows[nid]
            if bearing["assembly_seat"]["schema"] != "scaffold.roof_fitted_assembly_seat/4":
                fail("actual raised solid pocket and vertical shaft required")
            shaft = shafts[bearing["id"]]
            datums[nid+":SHAFT"] = list(origin)
        requests.append(_receiver_request(raw, {"node_id":nid,"port_names":list(datums),
                                               "points_mm":list(datums.values()),
                                               "mesh_size_mm":mesh_size_mm},nid,solid,shaft))
    return requests


def prepare_full_receiver_profile(snapshot: dict[str, Any], profile: dict[str, Any],
                                  worker: Callable[[dict[str, Any]], dict[str, Any]],
                                  *, mesh_size_mm: float = 40.) -> dict[str, Any]:
    """Generate every current matrix from actual geometry, then freeze profile.

    No previous matrix declaration is required or read. Existing archived
    independent rating selectors must not be carried across this generation.
    """
    from app.services.calculators.roof_framing_draft import propose_roof_framing

    candidate = deepcopy(profile)
    g = candidate["gravity_analysis"]
    g.pop("multiport_joint_stiffness_by_roof", None)
    catalog = g.pop("multiport_qualification_catalog", None)
    if catalog not in (None, []) or any(k in g for k in (
            "joint_assessments_by_roof","joint_rating_catalog","joint_qualification_catalog",
            "contact_qualification_catalog","vertical_contact_ratings_by_column","contact_envelopes_by_column")):
        fail("unrated complete physical source required")
    proposal = propose_roof_framing(snapshot, candidate)
    bindings = {}
    for roof in proposal["ancillary_geometry"]["roof_planes"]:
        raw = roof["properties"]["frame_analysis"]
        requests = receiver_requests(roof, mesh_size_mm=mesh_size_mm)
        rows = []
        for req in requests:
            row = worker(req)
            if not isinstance(row, dict) or row.get("node_id") != req["node_id"]:
                fail("worker returned wrong body identity")
            expected = {p["name"]:p["face_mm"] for p in req["ports"]}
            validate_port(row,expected,req["point_mm"],
                          req["volume_mm3"]*req["density_kn_m3"]/1e6,req["centroid_mm"])
            rows.append(row)
        bindings[roof["id"]] = {"schema":SCHEMA,
            "basis_ref":"Automatic nominal ideal continuous steel receiver FEM; stiffness and material qualification open",
            "physical_source_sha256":physical_source_digest(raw),"rows":rows}
    g["multiport_joint_stiffness_by_roof"] = bindings
    if catalog is not None:
        g["multiport_qualification_catalog"] = catalog
    check = propose_roof_framing(snapshot, candidate)
    if any(bindings[r["id"]]["physical_source_sha256"] != physical_source_digest(r["properties"]["frame_analysis"])
           for r in check["ancillary_geometry"]["roof_planes"]):
        fail("physical source changed during matrix binding")
    return candidate

def prepare_changed_receiver_profile(snapshot, seed, revised, worker, *, revised_snapshot=None):
    """Rebuild every changed receiver and reuse only identical local requests.

    Unlike the shell-only thickness binder this compares complete actual local
    CSG/ports/material/mass requests, including shifted receiving faces. The
    exact old matrix binding is checked before any reuse. No rating selectors
    can cross a geometry revision.
    """
    from app.services.calculators.roof_framing_draft import propose_roof_framing
    candidate=deepcopy(revised)
    g=candidate["gravity_analysis"]
    if ("multiport_joint_stiffness_by_roof" in g or
            g.get("multiport_qualification_catalog") not in (None,[])):
        fail("revised candidate must not carry previous physical matrices or ratings")
    # Restore the empty catalog only after the new physical matrices are bound.
    g.pop("multiport_qualification_catalog", None)
    oldg=seed["gravity_analysis"]
    archive_keys={"joint_assessments_by_roof","joint_rating_catalog","joint_qualification_catalog",
                  "contact_qualification_catalog","contact_envelopes_by_column","vertical_contact_ratings_by_column"}
    if archive_keys & (g.keys() | oldg.keys()):
        fail("unrated seed and revised source required")
    from app.services.calculators.roof_multiport_qualification import portable_load_catalog

    load_catalog=portable_load_catalog(oldg.get("multiport_qualification_catalog"))
    matrices=oldg["multiport_joint_stiffness_by_roof"]
    def roofs(p, source):
        rows=propose_roof_framing(source,p)["ancillary_geometry"]["roof_planes"]
        by_id={r["id"]:r for r in rows}
        if len(by_id)!=len(rows):
            fail("duplicate actual roof identity")
        return by_id
    target_snapshot = snapshot if revised_snapshot is None else revised_snapshot
    before,after=roofs(seed,snapshot),roofs(candidate,target_snapshot)
    if not before or set(before)!=set(after) or set(before)!=set(matrices):
        fail("same actual roof inventory required")
    bindings={}
    changed={}
    for rid in sorted(before):
        oldraw=before[rid]["properties"]["frame_analysis"]
        newraw=after[rid]["properties"]["frame_analysis"]
        binding=matrices[rid]
        if (binding["schema"]!=SCHEMA or
                binding["physical_source_sha256"]!=physical_source_digest(oldraw)):
            fail("stale original receiver binding")
        old={r["node_id"]:r for r in binding["rows"]}
        a={r["node_id"]:r for r in receiver_requests(before[rid])}
        b={r["node_id"]:r for r in receiver_requests(after[rid])}
        if not old or len(old)!=len(binding["rows"]) or set(old)!=set(a) or set(a)!=set(b):
            fail("same complete unique receiver inventory required")
        rows=[]
        changed[rid]=[]
        for nid in sorted(a):
            original=old[nid]
            req=a[nid]
            req["mesh_size_mm"]=original["mesh_size_mm"]
            new=b[nid]
            new["mesh_size_mm"]=original["mesh_size_mm"]
            def check(row,request):
                validate_port(row,{p["name"]:p["face_mm"] for p in request["ports"]},
                    request["point_mm"],request["volume_mm3"]*request["density_kn_m3"]/1e6,
                    request["centroid_mm"])
            check(original,req)
            if ({k:v for k,v in req.items() if k!="physical_source_sha256"}==
                    {k:v for k,v in new.items() if k!="physical_source_sha256"}):
                row=deepcopy(original)
            else:
                row=worker(new)
                changed[rid].append(nid)
            if row["node_id"]!=nid:
                fail("worker returned wrong receiver identity")
            check(row,new)
            rows.append(row)
        bindings[rid]={**deepcopy(binding),"physical_source_sha256":physical_source_digest(newraw),"rows":rows}
    g["multiport_joint_stiffness_by_roof"]=bindings
    g["multiport_qualification_catalog"]=load_catalog
    if any(bindings[rid]["physical_source_sha256"]!=physical_source_digest(
           roof["properties"]["frame_analysis"]) for rid,roof in roofs(candidate,target_snapshot).items()):
        fail("revised receiver source changed during binding")
    return candidate,changed
