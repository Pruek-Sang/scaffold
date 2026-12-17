"""Reversible WCS design study for fixed-envelope pilots. Never changes the measured register."""
from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations, pairwise
import math
from typing import Any

from .axis_distances import XYZ, segment_distance
from .pipe_axis_review import _structural_prisms, screen_pipe_axes

VERSION = "scaffold.pilot_pipe_axes/1"
DRAINS = {"drain", "soil", "waste"}
Row = dict[str, Any]


def _gravity(pipe: Row, direction: str) -> list[float] | None:
    """Signed offsets relative to the stack junction along the actual plan chainage."""
    from app.services.mep_materializer import _slope_percent

    out = pipe["id"] == "STACK-OUT-01"
    if direction not in ({"toward septic/tank"} if out else {"toward stack", "toward main stack"}):
        return None
    percent = _slope_percent(pipe.get("slope"))
    if percent is None:
        return None
    chainage = [0.]
    for a, b in pairwise(pipe["points"]):
        span = math.dist(a[:2], b[:2])
        if not span:
            return None
        chainage.append(chainage[-1] + span)
    ref = 0. if out else chainage[-1]
    return [(ref - station) * percent / 100 for station in chainage]


def _stack_xy(p: Row) -> tuple[float, float]:
    start = p["system"] == "supply" or p["id"] in {"STACK-OUT-01", "VENT-ROOF-OFFSET"}
    x, y, _ = p["points"][0 if start else -1]
    return x, y


def _bands(scene: Row, floor: Row, branches: list[Row], solids: list[Any]) -> Row:
    """Fit a pair of nominal service lanes in the model's above-door band, if available."""
    level = floor["elevation_m"]
    heads = [(op["z_bottom_m"] + op["height_m"], op["id"]) for op in scene["openings"]
             if op["floor_id"] == floor["id"] and op["opening_type"] == "door"]
    stops = [(s.bottom, s.identity) for s in solids if s.category in
             {"beams", "roof_tie_beams", "ceilings", "slabs"} and
             level < s.bottom <= level + floor["storey_height_m"]]
    if not heads or not stops:
        return {"reason": "missing_door_or_overhead_plane"}
    low, head = max(heads)
    high, stop = min(stops)
    widths = {kind: max((p["dn_mm"]/1000 for p in branches if p["system"] == kind), default=0.)
              for kind in ("vent", "supply")}
    slack = high - low - sum(widths.values())
    basis = dict(door_id=head, door_head_m=low, upper_id=stop, upper_m=high,
                 nominal_widths_m=widths, free_band_m=slack)
    if min(widths.values()) <= 0 or high - low <= max(widths.values()):
        return dict(basis, reason="no_individual_nominal_band")
    if slack <= 0:
        # No stacked layout fits. Screen a coplanar alternative on the original
        # XY routes. This must NOT imply lateral clearance at any crossing.
        return dict(basis, arrangement="coplanar_conflict_study", stacked_fit=False,
                    reason="no_two_lane_band", supply=(low + high)/2, vent=(low + high)/2)
    return dict(basis, arrangement="stacked_nominal_study", stacked_fit=True,
                supply=low + slack/3 + widths["supply"]/2,
                vent=high - slack/3 - widths["vent"]/2)


def _floor_design(scene: Row, floor: Row, pipes: list[Row], route: dict[str, Row], solids: list[Any]) -> Row:
    """Expose the highest nominal gravity layout under the slab before checking beams."""
    fid = floor["id"]
    slabs = [(sl["z_top_m"] - sl["thickness_m"], sl["id"]) for sl in scene["slabs"]
             if sl["floor_id"] == fid]
    data: Row = {"floor_id": fid, "level_m": floor["elevation_m"],
                 "band": _bands(scene, floor, pipes, solids), "trunks": {}}
    for kind in ("soil", "vent", "supply"):
        rows = [p for p in pipes if (p["system"] in DRAINS if kind == "soil" else p["system"] == kind)]
        if not rows:
            continue
        junctions = {_stack_xy(p) for p in rows}
        if len(junctions) != 1:
            data["trunks"][kind] = {"reason": "no_unique_junction"}
            continue
        if any(p["status"] != "derived_preliminary" or p["basis"] != "plan_projection_only"
               or any(pt[2] is not None for pt in p["points"]) for p in rows):
            # External, mixed or partial axes are not replaced by a profile.
            data["trunks"][kind] = {"reason": "preserve_supplied_route"}
            continue
        offsets: dict[str, list[float]] = {}
        if kind == "soil":
            for p in rows:
                falls = _gravity(p, route[p["id"]].get("direction_label", ""))
                if falls is not None:
                    offsets[p["id"]] = falls
            if not slabs or len(offsets) != len(rows):
                data["trunks"][kind] = {"reason": "missing_slab_grade_direction_or_plan_leg"}
                continue
            bottom, slab_id = min(slabs)
            # Tangency is deliberately retained as a warning. This is a limiting
            # centreline elevation, not an invert or an installation clearance.
            centre, governing = min((bottom - p["dn_mm"]/2000 - max(offsets[p["id"]]), p["id"]) for p in rows)
            data["gravity"] = {"slab_id": slab_id, "soffit_m": bottom, "governing_pipe": governing,
                               "method": "soffit_less_nominal_radius_less_branch_fall"}
        else:
            if kind not in data["band"]:
                data["trunks"][kind] = {"reason": data["band"]["reason"]}
                continue
            centre = data["band"][kind]
        x, y = next(iter(junctions))
        data["trunks"][kind] = {"xyz_m": (x, y, centre)}
        for p in rows:
            profile = offsets.get(p["id"], [0.] * len(p["points"]))
            p["points"] = [(a, b, centre + dz) for (a, b, _), dz in zip(p["points"], profile, strict=True)]
            p["vertex_status"] = ["inferred"] * len(profile)
            p["method"] = "signed_grade" if kind == "soil" else "horizontal_band_trial"
            p["direction"] = route[p["id"]].get("direction_label")
            p["drop_m"] = profile[0] - profile[-1]
            p["basis"] = "trial_xyz"
    return data


def _xyz(point: Any) -> XYZ | None:
    """Convert a complete 3-D coordinate to XYZ without substituting missing levels."""
    if len(point) != 3:
        return None
    x, y, z = point
    if x is None or y is None or z is None:
        return None
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in (x, y, z)):
        raise ValueError("Invalid pipe coordinate")
    return float(x), float(y), float(z)


def _station(a: XYZ, b: XYZ, x: XYZ, length: float) -> float:
    if length <= 0 or not math.isfinite(length):
        raise ValueError("Segment length must be positive")
    return (
        (x[0] - a[0]) * (b[0] - a[0])
        + (x[1] - a[1]) * (b[1] - a[1])
        + (x[2] - a[2]) * (b[2] - a[2])
    ) / (length * length)


def _is_endpoint(point: XYZ, row: Row) -> bool:
    for raw in (row["points"][0], row["points"][-1]):
        end_pt = _xyz(raw)
        if end_pt is not None and math.dist(point, end_pt) <= 1e-9:
            return True
    return False


def _pipes_in_proximity(pipes: list[Row]) -> Row:
    """Check different axes, retaining junctions as fitting reviews rather than clearing them."""
    contacts = []
    tested = missing = 0
    for first, second in combinations(pipes, 2):
        best = None
        interior = None
        radius_sum = (first["dn_mm"] + second["dn_mm"]) / 2000
        for i, (a, b) in enumerate(pairwise(first["points"])):
            for j, (c, d) in enumerate(pairwise(second["points"])):
                p_a, p_b, p_c, p_d = _xyz(a), _xyz(b), _xyz(c), _xyz(d)
                if p_a is None or p_b is None or p_c is None or p_d is None:
                    missing += 1
                    continue
                tested += 1
                distance, p, q = segment_distance(p_a, p_b, p_c, p_d)
                if best is None or distance < best[0]:
                    best = (distance, i, j, p, q)
                if distance > radius_sum + 1e-9:
                    continue
                # Do not let a common stack endpoint mask a second crossing or
                # a coincident length. Test the midpoint of collinear overlap.
                length = math.dist(p_a, p_b)
                if length > 0 and distance <= 1e-9:
                    start, end = sorted((_station(p_a, p_b, p_c, length), _station(p_a, p_b, p_d, length)))
                    left, right = max(0., start), min(1., end)
                    if right - left > 1e-9:
                        t = (left + right) / 2
                        mid: XYZ = (
                            p_a[0] + t * (p_b[0] - p_a[0]),
                            p_a[1] + t * (p_b[1] - p_a[1]),
                            p_a[2] + t * (p_b[2] - p_a[2]),
                        )
                        if segment_distance(mid, mid, p_c, p_d)[0] <= 1e-9:
                            p = q = mid
                joined = distance <= 1e-9 and _is_endpoint(p, first) and _is_endpoint(p, second)
                if not joined and (interior is None or distance < interior[0]):
                    interior = (distance, i, j, p, q)
        if best is None or best[0] > radius_sum + 1e-9:
            continue
        distance, i, j, p, q = interior or best
        junction = interior is None
        contacts.append(dict(pipe_ids=[first["id"], second["id"]], legs=[i, j],
                             witnesses_m=[p, q], axis_gap_m=distance, nominal_radius_sum_m=radius_sum,
                             shared_endpoint=junction, status="REVIEW_CONNECTION_OR_CONFLICT"))
    return {"tested_leg_pairs": tested, "missing_leg_pairs": missing, "nominal_candidates": contacts}


def pilot_pipe_study(scene: Row, routes: list[Row], panel: Row | None) -> Row:
    """Keep original axes, point evidence, nominal dimensions and source quantities intact."""
    sanitary = scene["sanitary"]
    route = {p["route_id"]: p for p in routes}
    evidence = sanitary.get("elevation_evidence", {})
    floors = {s["floor_number"]: s for s in scene["storeys"]}
    solids = _structural_prisms(scene)
    pipes: list[Row] = []
    grouped: dict[str, list[Row]] = defaultdict(list)
    for source in sanitary["pipes"]:
        pid = source["id"]
        if not source["points"] or pid not in route:
            continue
        p = {k: source[k] for k in ("id", "floor_id", "system", "dn_mm", "fixture_id", "source_id",
                                    "basis", "status", "points", "slope", "cross_storey") if k in source}
        p["vertex_status"] = evidence[pid]["vertices"]
        p["method"] = "frozen"
        pipes.append(p)
        grouped[p["floor_id"]].append(p)
    designs = {s["id"]: _floor_design(scene, s, grouped[s["id"]], route, solids) for s in floors.values()}
    unresolved = []
    for pid in sanitary["schematic_ids"]:
        r = route.get(pid, {})
        first, last = r.get("start_floor_number"), r.get("end_floor_number")
        kind = r.get("route_type")
        vertices = r.get("points") or []
        if (type(first) is not int or type(last) is not int
                or first not in floors or last not in floors or first >= last or len(vertices) < 2
                or kind not in {"soil", "supply", "vent"} or r.get("source_ref", {}).get("source_status") != "derived_preliminary"
                or any(v.get("z_m") is not None for v in vertices)):
            unresolved.append(pid)
            continue
        lower, upper = (floors[k]["id"] for k in (first, last))
        a, b = (designs[f]["trunks"].get(kind, {}).get("xyz_m") for f in (lower, upper))
        if (not a or not b or a[:2] != b[:2] or b[2] <= a[2]
                or (vertices[0]["x_m"], vertices[0]["y_m"]) != a[:2]
                or (vertices[-1]["x_m"], vertices[-1]["y_m"]) != b[:2]):
            unresolved.append(pid)
            continue
        # A new vertical axis between solved junctions. The drafting jog has no length.
        pipes.append({"id": pid, "source_id": r["source_ref"]["source_id"], "system": kind,
                      "floor_id": lower, "to_floor_id": upper, "cross_storey": True, "dn_mm": r["diameter_mm"],
                      "basis": "trial_xyz", "method": "junctions_only", "vertex_status": ["inferred"] * 2,
                      "points": [b, a] if kind == "soil" else [a, b],
                      "direction": "down" if kind == "soil" else "up"})
    study_scene = {**scene, "sanitary": {"pipes": pipes, "schematic_ids": sanitary["schematic_ids"]}}
    review = screen_pipe_axes(study_scene, panel, distances=True)
    pre = scene["pipe_axis_review"]["pending_z_projections"]

    def key(row: Row) -> tuple:
        return row["pipe_id"], row["leg"], row["category"], row["element_id"]

    prior = {key(row) for row in pre}
    matched = set()
    for row in review["distances"]:
        row["source_xy"] = key(row) in prior
        if row["source_xy"]:
            matched.add(key(row))
    return {"schema": VERSION, "run_id": review["run_id"], "source_model_hash": sanitary["model_hash"],
            "datum": "scene WCS / metres", "scope": "PRELIMINARY DESIGN STUDY ONLY",
            "installation_status": "NEEDS_EVIDENCE", "quantity_eligible": False,
            "limits": ["as_built_levels", "terminal_and_fixture_inverts", "supply_connection_and_pressure",
                       "roof_vent_termination_and_grade", "outer_diameters_and_fittings",
                       "sleeves_and_clearances", "walls_and_other_services"],
            "designs": designs, "axes": pipes, "unresolved_risers": unresolved,
            "source_xy_rows": len(pre), "matched_xy_rows": len(matched),
            "source_xy_pairs": len({(p, cat, el) for p, _, cat, el in prior}),
            "matched_xy_pairs": len({(p, cat, el) for p, _, cat, el in matched}),
            "vertex_counts": dict(Counter(s for p in pipes for s in p["vertex_status"])),
            "pipe_pairs": _pipes_in_proximity(pipes), "review": review}
