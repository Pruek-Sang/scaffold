"""Gravity serviceability of a two-primary-row orthogonal gable grid.

Physical member fields and port motions, not a whole-roof approval. The
supported span chord is measured in plan (conservative for sloped members).
Support axis motions are extrapolated from actual receiving ports; internal
hub deformation, load-basis applicability and other SLS effects remain open.
"""
from __future__ import annotations

import math
from copy import deepcopy
from itertools import pairwise, product

import numpy as np
from numpy.polynomial import Polynomial

from app.services.calculators.civil import thai_2567_roof_deflection_limit_mm
from app.services.calculators.roof_thai_sls import BASIS, V2, V3, fail, validate_request

TOL = 1e-6


def prepare_grid_candidate(snapshot, profile):
    """Opt in on V2, retaining identical physical inputs and local matrices."""
    from app.services.calculators.roof_framing_draft import propose_roof_framing
    from app.services.calculators.roof_multiport_reanalysis import (
        physical_source_digest,
    )

    candidate = deepcopy(profile)
    g = candidate["gravity_analysis"]
    matrices = g.pop("multiport_joint_stiffness_by_roof", None)
    catalog = g.pop("multiport_qualification_catalog", None)
    if (not matrices or g.get("relative_deflection_diagnostics", {}).get("schema") != V2
            or catalog not in (None, [])
            or any(k in g for k in ("joint_assessments_by_roof", "joint_rating_catalog",
                                    "joint_qualification_catalog", "contact_qualification_catalog",
                                    "contact_envelopes_by_column", "vertical_contact_ratings_by_column"))):
        fail("unrated V2 physical candidate required for grid analysis")

    def frames(p):
        result = propose_roof_framing(snapshot, p)
        return {r["id"]: r["properties"]["frame_analysis"]
                for r in result["ancillary_geometry"]["roof_planes"]}

    before = frames(candidate)
    old = deepcopy(g["relative_deflection_diagnostics"])
    g["relative_deflection_diagnostics"]["schema"] = V3
    validate_request(g["relative_deflection_diagnostics"], g["combinations"])
    after = frames(candidate)
    if set(before) != set(after) or set(before) != set(matrices):
        fail("grid source changed physical roof inventory")
    rebound = {}
    for rid, row in matrices.items():
        restored = {**after[rid], "relative_deflection_diagnostics": old}
        if (row["physical_source_sha256"] != physical_source_digest(before[rid])
                or physical_source_digest(restored) != physical_source_digest(before[rid])):
            fail("grid source changed physical inputs or matrix binding")
        rebound[rid] = {**row, "physical_source_sha256": physical_source_digest(after[rid])}
    g["multiport_joint_stiffness_by_roof"] = rebound
    if catalog is not None:
        g["multiport_qualification_catalog"] = catalog
    return candidate


def grid_paths(joints, bearings, by_member, layout_source):
    """Derive each span from actual contiguous axes, roles and support nodes.

    Only the explicitly recognized rectangular gable grid is supported.
    A missing edge, role, bearing or unsupported topology cannot pass.
    """
    roles = {r["id"]: r["role"] for r in layout_source["members"]}
    if (set(roles) != set(by_member)
            or len(roles) != len(layout_source["members"])
            or set(roles.values()) != {"rafter", "purlin", "eave_beam", "tie"}):
        fail("grid requires exact four-role member inventory")
    points = {n: np.asarray(r["point_mm"], dtype=float) for n, r in joints.items()}
    ends = {mid: tuple(row[end].split(":", 1)[0] for end in ("start", "end"))
            for mid, row in by_member.items()}
    if any(n not in points for pair in ends.values() for n in pair):
        fail("grid endpoint not in joint inventory")
    eave = [m for m, role in roles.items() if role == "eave_beam"]
    first = points[ends[eave[0]][1]] - points[ends[eave[0]][0]]
    u = int(np.argmax(np.abs(first[:2])))
    v = 1-u
    xs = sorted({float(p[u]) for p in points.values()})
    ys = sorted({float(p[v]) for p in points.values()})
    grid = {(float(p[u]), float(p[v])): n for n, p in points.items()}
    if (len(xs) < 3 or len(ys) < 3 or len(grid) != len(points)
            or set(grid) != set(product(xs, ys))):
        fail("grid requires one actual joint at every rectangular station")
    roots = {r["node_id"] for r in bearings.values()}
    if len(roots) != len(bearings) or not roots <= points.keys():
        fail("grid bearing inventory differs")
    rows = sorted({float(points[n][v]) for n in roots})
    if len(rows) != 2 or not ys[0] < rows[0] < rows[1] < ys[-1]:
        fail("grid requires two interior primary rows")
    # Each transverse station has the same roof profile and the primary rows
    # are level. This excludes warped, asymmetric or non-gable support paths.
    for y in ys:
        if max(points[grid[x, y]][2] for x in xs)-min(
                points[grid[x, y]][2] for x in xs) > TOL:
            fail("grid transverse profile differs between frames")
    if abs(points[grid[xs[0], rows[0]]][2]-points[grid[xs[0], rows[1]]][2]) > TOL:
        fail("grid primary rows are not level")

    edges = {}
    for mid, pair in ends.items():
        key = (roles[mid], frozenset(pair))
        if len(key[1]) != 2 or key in edges:
            fail("grid duplicate or zero-length edge")
        edges[key] = mid
    used = set()
    paths = []

    def edge(role, a, b):
        mid = edges.get((role, frozenset((a, b))))
        if mid is None or mid in used:
            fail("grid missing or reused physical span edge")
        used.add(mid)
        return mid

    def receiver_ports(n, role):
        ports = sorted(by_member[m][e] for m in ends if roles[m] == role
                       for e in ("start", "end") if by_member[m][e].split(":", 1)[0] == n)
        if not ports:
            fail("grid lacks actual receiving member port")
        return ports

    def support(n, role):
        return {"node": n, "ports": [n+":SHAFT"] if role == "shaft" else receiver_ports(n, role)}

    def add(role, axis, chain, support_rows, kind):
        if len(chain) < 2:
            return
        mids = [edge(role, a, b) for a, b in pairwise(chain)]
        a, b = (float(points[n][axis]) for n in (chain[0], chain[-1]))
        if b-a <= TOL or any(points[n][axis] < a-TOL or points[n][axis] > b+TOL for n in chain):
            fail("grid nonpositive or nonmonotone span")
        paths.append({"role": role, "axis": axis, "nodes": chain, "member_ids": mids,
                      "interval_mm": [a, b], "kind": kind, "supports": support_rows})

    def split(role, axis, chain, indices, receiver):
        left, right = indices
        if left:
            add(role, axis, chain[:left+1], [support(chain[left], receiver)], "cantilever")
        add(role, axis, chain[left:right+1],
            [support(chain[left], receiver), support(chain[right], receiver)], "supported")
        if right < len(chain)-1:
            add(role, axis, chain[right:], [support(chain[right], receiver)], "cantilever")

    for y in rows:
        chain = [grid[x, y] for x in xs]
        idx = [i for i, n in enumerate(chain) if n in roots]
        if len(idx) != 2:
            fail("grid requires two actual bearings on each primary row")
        split("eave_beam", u, chain, idx, "shaft")
    for x in xs:
        chain = [grid[x, y] for y in ys]
        i, j = (ys.index(y) for y in rows)
        split("rafter", v, chain, [i, j], "eave_beam")
        add("tie", v, [chain[i], chain[j]],
            [support(chain[i], "eave_beam"), support(chain[j], "eave_beam")], "supported")
    for y in ys:
        if y in rows:
            continue
        for a, b in pairwise([grid[x, y] for x in xs]):
            add("purlin", u, [a, b], [support(a, "rafter"), support(b, "rafter")], "supported")
    if used != set(roles):
        fail("grid span coverage differs from complete physical member inventory")
    return paths


def _port_axis_vertical(model, name, point, total, dead, effect):
    """Port rigid-motion transport to axis; not internal continuum displacement."""
    node = model.nodes[name]
    values = np.array([getattr(node, k)[total] for k in ("DX", "DY", "DZ", "RX", "RY", "RZ")])
    if effect in ("live", "wind"):
        values -= np.array([getattr(node, k)[dead] for k in ("DX", "DY", "DZ", "RX", "RY", "RZ")])
    delta = np.asarray(point)/1000. - np.array([node.X, node.Y, node.Z])
    z = float((values[:3] + np.cross(values[3:], delta))[2]*1000.)
    if not math.isfinite(z):
        fail("grid support motion is nonfinite")
    return z


def _peak_difference(poly, a, b):
    difference = poly-Polynomial([a, b-a]).convert(domain=poly.domain, window=poly.window)
    stations = [0., 1.]
    for root in difference.deriv().roots():
        root = complex(root)
        if abs(root.imag) <= 1e-9 and 0. < root.real < 1.:
            stations.append(root.real)
    values = [abs(float(difference(t))) for t in stations]
    if not all(map(math.isfinite, values)):
        fail("grid deflection is nonfinite")
    return max(values)


def wind_increment_pairs(raw):
    """Pair each frozen SLS wind case with an independently solved no-wind baseline.

    Unilateral support contact is nonlinear: subtract actual equilibrated
    displacement fields, not load factors or extrapolated linear responses.
    Missing/ambiguous baselines are recorded as incomplete, never passed.
    """
    packet = raw.get("roof_normal_pressure_transfer", {}).get("wind_design_basis")
    if packet is None:
        return None
    combos = raw["load_combinations"]
    winds = set(packet["cases"])
    pairs, missing = {}, []
    for name, state in sorted(packet["classifications"].items()):
        if state != "SLS":
            continue
        factors = {k:v for k,v in combos[name].items() if k not in winds and v != 0.}
        matches = [k for k,v in combos.items() if not set(v)&winds
                   and {a:b for a,b in v.items() if b != 0.} == factors]
        if len(matches) == 1:
            pairs[name] = matches[0]
        else:
            missing.append(name)
    return {"pairs":pairs, "unmatched":missing, "basis_kind":packet["basis_kind"]}


def assess_grid_paths(request, joints, bearings, elements, by_member, model, layout_source,
                      *, wind_increments=None):
    from app.services.calculators.roof_frame_analysis import (
        _displacement_curve,
        _load_intervals,
    )

    paths = grid_paths(joints, bearings, by_member, layout_source)
    total, dead = request["total_case"], request["dead_case"]
    effects = [("dead_plus_live", total, dead), ("live", total, dead)]
    if wind_increments is not None:
        effects.extend(("wind", case, base) for case,base in wind_increments["pairs"].items())
    checks = []
    for path in paths:
        axis = path["axis"]
        a, b = path["interval_mm"]
        length = b-a
        cantilever = path["kind"] == "cantilever"
        for effect, active, baseline in effects:
            ranges = []
            for support in path["supports"]:
                point = joints[support["node"]]["point_mm"]
                z = [_port_axis_vertical(model, name, point, active, baseline, effect)
                     for name in support["ports"]]
                ranges.append((min(z), max(z)))
            references = [(z, z) for z in ranges[0]] if cantilever else list(product(*ranges))
            demand = 0.
            controlling = None
            for mid in path["member_ids"]:
                if len(elements[mid].sub_members) != 1:
                    fail("grid requires one physical cut body per edge")
                part, = elements[mid].sub_members.values()
                direction = part.T()[:3, :3]
                p0 = (part.i_node.X, part.i_node.Y)[axis]*1000.
                p1 = (part.j_node.X, part.j_node.Y)[axis]*1000.
                if min(p0, p1) < a-TOL or max(p0, p1) > b+TOL:
                    fail("grid cut body outside declared support span")
                for lo, hi in _load_intervals(part, True):
                    poly = Polynomial([0.], domain=[0., 1.], window=[-1., 1.])
                    for idx, local_axis in enumerate(("dx", "dy", "dz")):
                        if abs(direction[idx, 2]) < 1e-12:
                            continue
                        curve, _, _ = _displacement_curve(part, local_axis, active, mid, lo, hi)
                        if effect in ("live", "wind"):
                            d, _, _ = _displacement_curve(part, local_axis, baseline, mid, lo, hi)
                            curve = curve-d
                        poly = poly+curve*(1000.*direction[idx, 2])
                    t0, t1 = ((p0+(p1-p0)*t-a)/length for t in (lo, hi))
                    value = max(_peak_difference(poly, z0+(z1-z0)*t0, z0+(z1-z0)*t1)
                                for z0, z1 in references)
                    if controlling is None or value > demand:
                        demand, controlling = value, mid
            if controlling is None:
                fail("grid missing physical displacement field")
            limit = thai_2567_roof_deflection_limit_mm(length, request["ceiling"], effect,
                                                       cantilever=cantilever)
            checks.append({**path, "effect": effect, "projected_span_mm": length,
                           **({"wind_case": active, "baseline_case": baseline} if effect=="wind" else {}),
                           "support_axis_reference_ranges_mm": [list(r) for r in ranges],
                           "demand_mm": demand, "limit_mm": limit, "utilization": demand/limit,
                           "controlling_member_id": controlling})
    covered = {m for p in paths for m in p["member_ids"]}
    if covered != set(elements):
        fail("grid field inventory differs from actual members")
    gravity_checks = [r for r in checks if r["effect"]!="wind"]
    wind_checks = [r for r in checks if r["effect"]=="wind"]
    result = {"schema": "scaffold.roof_thai_2567_grid_gravity_serviceability/1",
            "basis_ref": BASIS, "ceiling_assumption": request["ceiling"],
            "total_case": total, "dead_case": dead, "checks": gravity_checks,
            "max_utilization": max(r["utilization"] for r in gravity_checks),
            "covered_member_ids": sorted(covered), "unassessed_member_ids": [],
            "scope": "grid_gravity_beam_fields_with_port_extrapolated_support_axes",
            "unverified": ["ceiling_applicability", "actual_wind", "hub_interior_deflection",
                           "covering_and_support_drift", "vibration", "support_axis_extrapolation"],
            "capacity_approval": False}

    if wind_increments is not None:
        result["wind_increment_screen"] = {
            "schema":"scaffold.roof_thai_grid_wind_increment/1",
            "scope":"vertical_relative_wind_increment_on_actual_support_paths",
            **wind_increments, "checks":wind_checks,
            "max_utilization":max((r["utilization"] for r in wind_checks), default=None),
            "within_declared_limits":bool(wind_checks and not wind_increments["unmatched"]
                                          and all(r["utilization"]<=1. for r in wind_checks)),
            "capacity_approval":False}
    return result


def prepare_wind_grid_profile(snapshot, profile):
    """Opt in to V4 while preserving archived V3 output and the local matrices."""
    from app.services.calculators.roof_framing_draft import propose_roof_framing
    from app.services.calculators.roof_multiport_reanalysis import (
        physical_source_digest,
    )
    from app.services.calculators.roof_thai_sls import V4

    candidate=deepcopy(profile)
    g=candidate["gravity_analysis"]
    matrices=g.pop("multiport_joint_stiffness_by_roof",None)
    catalog=g.pop("multiport_qualification_catalog",None)
    if (not matrices or catalog!=[] or g["relative_deflection_diagnostics"]["schema"]!=V3
            or any(k in g for k in ("joint_assessments_by_roof","joint_rating_catalog",
                   "joint_qualification_catalog","contact_qualification_catalog",
                   "contact_envelopes_by_column","vertical_contact_ratings_by_column"))):
        fail("unrated V3 physical candidate with explicit wind required")
    def frames():
        return {r["id"]:r["properties"]["frame_analysis"] for r in
                propose_roof_framing(snapshot,candidate)["ancillary_geometry"]["roof_planes"]}
    before=frames()
    g["relative_deflection_diagnostics"]["schema"]=V4
    after=frames()
    if set(before)!=set(after) or set(before)!=set(matrices):
        fail("roof inventory changed")
    for rid,raw in after.items():
        if wind_increment_pairs(raw) is None:
            fail("frozen wind basis required")
        restored=deepcopy(raw)
        restored["relative_deflection_diagnostics"]["schema"]=V3
        if (physical_source_digest(restored)!=physical_source_digest(before[rid])
                or matrices[rid]["physical_source_sha256"]!=physical_source_digest(before[rid])):
            fail("physical geometry or previous binding changed")
        matrices[rid]["physical_source_sha256"]=physical_source_digest(raw)
    g["multiport_joint_stiffness_by_roof"]=matrices
    g["multiport_qualification_catalog"]=[]
    return candidate
