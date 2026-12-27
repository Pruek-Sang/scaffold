"""Draft gutters, downpipes and ground pits for the eaves of a frozen roof.

Flow comes from the roof face area and a stated rainfall. Capacities come from Manning's formula and
a weir at the outlet. The connection to the public drain is not designed here.
"""

from __future__ import annotations

from copy import deepcopy
import math
from typing import Any

from app.services.calculators.province_basis import REGIONAL_RAIN, design_rain
from app.services.calculators.roof_draft_design import BASIS, DraftRoofError

RULE = "muji_eave_end_v2"
GUTTER_WIDTH = 130.0
GUTTER_OFFSET = GUTTER_WIDTH / 2
# The outer lip stays under the sheet, so water in a blocked gutter spills outwards and not under the roof.
LIP_ABOVE_EAVE = -25.0
# Runs frozen before 24 Dec 2026 hold the lip 60 mm above the eave. They still open with their own levels.
FORMER_LIPS = (60.0,)
INVERT_BELOW_LIP = 80.0
FLOW_DEPTH = 50.0
GUTTER_FALL = 1 / 250
PIPE_FALL = 1 / 100
BRACKET_SPACING = 600.0
WALL_GAP = 80.0
SHOE_Z = 150.0
PIT_Z = -100.0
PIT_DISTANCE = 1100.0
PIT_SIZE = 300.0
PIT_DEPTH = 400.0
NECK_REACH = 400.0


def _lpm(cubic_metres_per_second: float) -> float:
    return round(cubic_metres_per_second * 60_000, 3)


def _pipe_capacity(diameter_mm: float) -> float:
    d = diameter_mm / 1000
    return _lpm(math.pi * d * d / 4 * (d / 4) ** (2 / 3) * math.sqrt(PIPE_FALL) / BASIS["pvc_manning_n"])


def _pipe_ref(diameter_mm: float) -> str:
    return f"Manning full bore, PVC {diameter_mm:g} mm, fall 1:100, n {BASIS['pvc_manning_n']}; draft lower bound"


def draft_pipe_sizes(properties: dict[str, Any]) -> dict[str, float]:
    """Resolve nominal PVC sizes only for complete, unambiguous draft outlet paths."""
    net = ((properties.get("drainage_hydraulics") or {}).get("conveyance") or {})
    outlets = (properties.get("drainage_layout") or {}).get("outlets", [])
    runs = net.get("runs", [])
    links = net.get("outlet_links", [])
    sizes = {o["id"]: o.get("diameter_mm") for o in outlets}
    by_id = {r["id"]: r for r in runs}
    linked = {link["outlet_id"] for link in links}
    if (len(sizes) != len(outlets) or len(by_id) != len(runs)
            or linked != sizes.keys() or len(links) != len(linked)):
        return {}
    resolved: dict[str, float] = {}
    for link in links:
        diameter = sizes[link["outlet_id"]]
        if type(diameter) not in (int, float) or not math.isfinite(diameter) or diameter <= 0:
            return {}
        key = link.get("run_id")
        while key:
            row = by_id.get(key)
            if (key in resolved or not row or row.get("capacity_ref") != _pipe_ref(diameter)
                    or row.get("capacity_lpm") != _pipe_capacity(diameter)):
                return {}
            resolved[key] = diameter
            key = row.get("next_run_id")
            if not key and not row.get("receiver_ref"):
                return {}
    return resolved if resolved.keys() == by_id.keys() else {}


def _gutter_capacity() -> float:
    width, depth = GUTTER_WIDTH / 1000, FLOW_DEPTH / 1000
    area = width * depth
    radius = area / (width + 2 * depth)
    return _lpm(area * radius ** (2 / 3) * math.sqrt(GUTTER_FALL) / BASIS["gutter_manning_n"])


def _outlet_capacity(diameter_mm: float) -> float:
    return _lpm(1.67 * math.pi * diameter_mm / 1000 * (FLOW_DEPTH / 1000) ** 1.5)


def _face_eave(face: dict[str, Any], eaves: list[Any]) -> tuple[list[float], list[float]]:
    from shapely.geometry import LineString, Polygon

    shape = Polygon([v[:2] for v in face["vertices_mm"]]).boundary.buffer(1e-6)
    rows = [edge for edge in eaves if shape.covers(LineString([v[:2] for v in edge]))]
    if len(rows) != 1:
        raise DraftRoofError("Each roof face needs one low eave")
    return rows[0][0], rows[0][1]


HIP_RULE = "hip_six_eaves/1"
# These leaders carry on past the end of their gutter to the side wall instead of the wall below the eave.
# F1 is the front eave over the entry: straight down it would run through the canopy, landing and steps.
HIP_ALONG_GUTTER = ("F1", "F5", "F6")
FORMER_HIP_ALONG_GUTTER = ("F5", "F6")


def hip_span(solved: dict[str, Any], face: dict[str, Any]) -> tuple[list[float], list[float], bool]:
    """Cut the two high ends at the valley mitre and separate the two rear outlets.

    The declared L solver numbers faces by adjacency before reflection. Find the
    common vertex geometrically rather than treating world X as the parking hand.
    """
    from app.services.calculators.roof_geometry import DECLARED_HIP_SOLVER_ID

    if solved.get("solver_id") != DECLARED_HIP_SOLVER_ID or len(solved["faces"]) != 6:
        raise DraftRoofError("Expected six faces from the declared L hip solver")
    key = face["id"]
    neighbour = {"F1": "F2", "F2": "F3", "F3": "F2", "F4": "F3", "F5": "F4", "F6": "F1"}[key]
    adjacent, = [f for f in solved["faces"] if f["id"] == neighbour]
    adjacent_edge = _face_eave(adjacent, solved["eaves"])
    a, b = _face_eave(face, solved["eaves"])
    if (a in adjacent_edge) == (b in adjacent_edge):
        raise DraftRoofError("Ambiguous low end of a hip eave")
    low_first = a in adjacent_edge
    low_trim = 100.0 if key in ("F2", "F3") else 0.0
    high_trim = GUTTER_OFFSET if key in ("F5", "F6") else 0.0
    first, last = (low_trim, high_trim) if low_first else (high_trim, low_trim)
    length = math.dist(a, b)
    if length <= first + last + 200:
        raise DraftRoofError("Not enough eave for two bracket stations")
    direction = [(b[i] - a[i]) / length for i in (0, 1)]
    return ([a[i] + direction[i] * first for i in (0, 1)] + [a[2]],
            [b[i] - direction[i] * last for i in (0, 1)] + [b[2]], low_first)


def hip_declaration(
    roof: dict[str, Any], lip_mm: float = LIP_ABOVE_EAVE, *, along_gutter: tuple[str, ...] = HIP_ALONG_GUTTER,
    rain: tuple[float, str] | None = None,
) -> dict[str, Any]:
    """Route the leaders outside the occupied L and away from the open terrace."""
    from shapely.geometry import LineString, Polygon

    solved = roof["properties"]["solved_geometry"]
    footprint = Polygon(solved["inputs"]["footprint_mm"])
    if not footprint.is_valid or len(solved["eaves"]) != 6:
        raise DraftRoofError("Invalid support polygon or eave count")
    declaration = eave_end_declaration(roof, (0., 0.), [], 100., hip=True, lip_mm=lip_mm, along_gutter=along_gutter,
                                        rain=rain)
    net = declaration["hydraulics"]["conveyance"]
    paths = [LineString([p[:2] for p in run["points_mm"]]) for run in net["run_paths"]
             if run["id"].endswith("-B")]
    if (len(paths) != 6 or any(path.distance(footprint) < 100. for path in paths)
            or any(a.distance(b) <= 100. for i, a in enumerate(paths) for b in paths[:i])):
        raise DraftRoofError("Rainwater paths overlap or enter the building footprint")
    return declaration


def with_hip_gutters(snapshot: dict[str, Any], site: Any = None) -> dict[str, Any]:
    from app.services.calculators.roof_drainage_draft import KEY, freeze_eave_drainage
    from app.services.calculators.roof_geometry import DECLARED_HIP_SOLVER_ID

    roofs = snapshot["ancillary_geometry"]["roof_planes"]
    if len(roofs) != 1 or KEY in snapshot:
        return snapshot
    roof = roofs[0]
    props = roof.get("properties") or {}
    solved = props.get("solved_geometry") or {}
    if (roof.get("source") != "ai" or roof.get("status") != "preliminary" or roof.get("design_run_id") is not None
            or solved.get("solver_id") != DECLARED_HIP_SOLVER_ID or len(solved["faces"]) != 6
            or {"drainage_layout", "drainage_hydraulics", "downspout_positions", "drainage_type"} & props.keys()
            or roof.get("downspout_positions")):
        return snapshot
    result = freeze_eave_drainage(snapshot, {roof["id"]: hip_declaration(roof, rain=design_rain(site))})
    result["hip_drainage_rule"] = HIP_RULE
    return result


def declared_lip(roof: dict[str, Any], declaration: Any) -> float:
    """Gutter lip above the eave line of a frozen declaration. Unknown levels return the present rule and fail its replay."""
    try:
        high = max(z for row in declaration["hydraulics"]["conveyance"]["gutter_grades"] for z in row["endpoint_z_mm"])
        lip = high + INVERT_BELOW_LIP - roof["properties"]["solved_geometry"]["eave_elevation_mm"]
    except (KeyError, TypeError, ValueError):
        return LIP_ABOVE_EAVE
    return next((former for former in FORMER_LIPS if abs(lip - former) < 0.01), LIP_ABOVE_EAVE)


def declared_rain(declaration: Any) -> tuple[float, str] | None:
    """Regional rain of a frozen declaration. Any other value returns the usual draft rain and fails its replay."""
    hydraulics = declaration.get("hydraulics") if isinstance(declaration, dict) else None
    if not isinstance(hydraulics, dict):
        return None
    stored = (hydraulics.get("rainfall_intensity_mm_h"), hydraulics.get("basis_ref"))
    return next((rain for rain in REGIONAL_RAIN.values() if rain == stored), None)


def is_hip_declaration(roof: dict[str, Any], declaration: Any) -> bool:
    """Whether the present rule, or the former F1 leader of older Runs, gives exactly this declaration."""
    lip, rain = declared_lip(roof, declaration), declared_rain(declaration)
    return any(declaration == hip_declaration(roof, lip, along_gutter=along, rain=rain)
               for along in (HIP_ALONG_GUTTER, FORMER_HIP_ALONG_GUTTER))


def has_receiver_ratings(declaration: dict[str, Any]) -> bool:
    """Older declarations contain only per-face outlets."""
    hydraulics = declaration.get("hydraulics")
    network = hydraulics.get("conveyance") if isinstance(hydraulics, dict) else None
    return isinstance(network, dict) and "receiver_ratings" in network


def with_receiver_ratings(expected: dict[str, Any], supplied: dict[str, Any]) -> dict[str, Any]:
    """Accept only pit ratings on the exact recomputed MUJI route, including each upstream outlet."""
    if supplied == expected:
        return expected
    other = deepcopy(supplied)
    try:
        ratings = other["hydraulics"]["conveyance"].pop("receiver_ratings")
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Roof drainage basis differs from the source eave and columns") from exc
    if other != expected:
        raise ValueError("Roof drainage basis differs from the source eave and columns")
    network = expected["hydraulics"]["conveyance"]
    terminals = {row["receiver_ref"] for row in network["runs"] if "receiver_ref" in row}
    if not isinstance(ratings, list) or not ratings:
        raise ValueError("Expected a nonempty list of roof receiver ratings")
    for row in ratings:
        if not isinstance(row, dict) or set(row) != {"id", "capacity_lpm", "capacity_ref"}:
            raise ValueError("Expected receiver id, capacity_lpm and capacity_ref")
        identity, capacity, reference = row["id"], row["capacity_lpm"], row["capacity_ref"]
        if not isinstance(identity, str) or identity not in terminals:
            raise ValueError("Unknown or duplicate terminal receiver on this roof")
        terminals.remove(identity)
        if (type(capacity) not in (int, float) or not math.isfinite(capacity) or capacity <= 0
                or not isinstance(reference, str) or not reference.strip()):
            raise ValueError("Receiver rating requires positive finite capacity and a source reference")
    result = deepcopy(expected)
    result["hydraulics"]["conveyance"]["receiver_ratings"] = ratings
    return result


def eave_end_declaration(
    roof: dict[str, Any], away_from: tuple[float, float], columns: list[dict[str, Any]], diameter_mm: float,
    *, hip: bool = False, lip_mm: float = LIP_ABOVE_EAVE, along_gutter: tuple[str, ...] = HIP_ALONG_GUTTER,
    rain: tuple[float, str] | None = None,
) -> dict[str, Any]:
    """Select one outlet at the free end of every gutter and route it to a pit clear of the footing."""
    solved, trim = roof["properties"]["solved_geometry"], roof["properties"]["edge_trim"]
    rain_mm_h, rain_ref = rain or (BASIS["rainfall_mm_h"], BASIS["rain_source"])
    fascias = {tuple(sorted((round(p[0], 3), round(p[1], 3)) for p in row["vertices_mm"][:2])): row["id"]
               for row in trim["faces"] if row["edge_kind"] == "eaves"}
    pipe, gutter = _pipe_capacity(diameter_mm), _gutter_capacity()
    pipe_ref = _pipe_ref(diameter_mm)
    gutter_ref = (f"Manning, {GUTTER_WIDTH:g} mm wide gutter, {FLOW_DEPTH:g} mm flow, fall 1:250, "
                  f"n {BASIS['gutter_manning_n']}; draft")
    fall_ref = "Draft assumption: gutter 1:250, ground pipe 1:100"
    outlets: dict[str, Any] = {}
    net: dict[str, list[dict[str, Any]]] = {key: [] for key in (
        "gutter_ratings", "runs", "outlet_links", "gutter_grades", "vertical_drops",
        "receiver_points", "run_paths", "gutter_fixings")}
    capacities = []
    for face in solved["faces"]:
        identity = str(face["id"])
        raw = _face_eave(face, solved["eaves"])
        fx, fy = face["fall_direction_xy"]
        if hip:
            start, end, low_first = hip_span(solved, face)
            near, far = (start[:2], end[:2]) if low_first else (end[:2], start[:2])
        else:
            start, end = raw
            near, far = sorted(([p[0], p[1]] for p in raw), key=lambda p: -math.dist(p, away_from))
        outlet = [round(near[0] + fx * GUTTER_OFFSET, 3), round(near[1] + fy * GUTTER_OFFSET, 3)]
        outlets[identity] = [outlet, diameter_mm, GUTTER_OFFSET]
        length = math.dist(near, far)
        high = round(start[2] + lip_mm - INVERT_BELOW_LIP, 3)
        low = round(high - length * GUTTER_FALL - 0.1, 3)
        gid, oid = f"G-{identity}", f"DP-{identity}"
        drop, shoe, pit = f"RW-{identity}-A", f"RW-{identity}-B", f"RAIN-PIT-{roof['plane_label']}-{identity}"
        along = [(near[i] - far[i]) / length for i in (0, 1)]
        if hip:
            # Wall support locations and shoes are proposals, never verified anchors.
            corner = min(solved["inputs"]["footprint_mm"], key=lambda p: math.dist(outlet, p))
            centre = (float(corner[0]), float(corner[1]))
            if identity not in along_gutter:
                along = [fx, fy]
            side = 250.0
        else:
            column = min(columns, key=lambda c: (math.dist((c["x_mm"], c["y_mm"]), outlet), c["id"]))
            centre = (column["x_mm"], column["y_mm"])
            side = column["width_mm"] / 2 + WALL_GAP
        if math.dist(centre, outlet) > NECK_REACH:
            # Swan neck under the eave back to the exterior support line.
            wall = [round(centre[i] + along[i] * side, 3) for i in (0, 1)]
            bottom = round(start[2] - trim["fascia_drop_mm"] - diameter_mm * 0.6, 3)
            neck = round(bottom - math.dist(outlet, wall), 3)
            away = along
            path = [[*outlet, bottom], [*wall, neck], [*wall, SHOE_Z]]
            if neck <= SHOE_Z:
                raise DraftRoofError("The eave is too low for this downpipe route")
        else:
            bottom, away = SHOE_Z, [fx, fy]
            path = [[*outlet, bottom]]
        foot = path[-1]
        reach = (1400.0 if hip else PIT_DISTANCE) - sum((foot[i] - centre[i]) * away[i] for i in (0, 1))
        target = [round(foot[0] + away[0] * reach, 3), round(foot[1] + away[1] * reach, 3), PIT_Z]
        path.append(target)
        step = math.ceil((length - 200.0) / BRACKET_SPACING)
        key = tuple(sorted((round(p[0], 3), round(p[1], 3)) for p in raw))
        capacities.append({"outlet_id": oid, "capacity_lpm": _outlet_capacity(diameter_mm),
                           "capacity_ref": f"Weir at a {diameter_mm:g} mm outlet, {FLOW_DEPTH:g} mm head, C 1.67; draft"})
        net["gutter_ratings"].append({"id": gid, "capacity_lpm": gutter, "capacity_ref": gutter_ref})
        net["runs"] += [
            {"id": drop, "capacity_lpm": pipe, "capacity_ref": pipe_ref, "next_run_id": shoe},
            {"id": shoe, "capacity_lpm": pipe, "capacity_ref": pipe_ref, "receiver_ref": pit},
        ]
        net["outlet_links"].append({"outlet_id": oid, "run_id": drop})
        # The downstream pit has a location only. Pipe capacity cannot rate a site outfall.
        net["gutter_grades"].append({
            "id": gid, "outlet_id": oid, "minimum_slope": round(GUTTER_FALL, 6), "basis_ref": fall_ref,
            "endpoint_z_mm": [low, high] if near == [start[0], start[1]] else [high, low]})
        net["vertical_drops"].append({"outlet_id": oid, "run_id": drop, "bottom_z_mm": bottom,
                                      "basis_ref": "Draft pipe position at the gutter outlet"})
        net["receiver_points"].append({"id": pit, "point_mm": target})
        net["run_paths"] += [
            {"id": drop, "points_mm": [[*outlet, low], [*outlet, bottom]]},
            {"id": shoe, "points_mm": path, "minimum_slope": PIPE_FALL, "minimum_slope_basis_ref": fall_ref},
        ]
        net["gutter_fixings"].append({
            "id": gid, "fascia_id": fascias[key], "bracket_ref": "Gutter bracket product to be selected",
            "basis_ref": "Draft spacing 600 mm, first bracket 100 mm from each end",
            "maximum_spacing_mm": BRACKET_SPACING, "maximum_end_mm": 100.0,
            "points_mm": [[*(round(start[k] + (end[k] - start[k]) * (100.0 + (length - 200.0) * i / step) / length, 6)
                             for k in (0, 1)), round(start[2] - 50.0, 3)] for i in range(step + 1)]})
    if hip:
        for row in outlets.values():
            row.append(HIP_RULE)
    return {
        "schema": "scaffold.roof_eave_drainage_draft/1", "outlets": outlets,
        "hydraulics": {
            "rainfall_intensity_mm_h": rain_mm_h, "runoff_coeff": BASIS["runoff"],
            "basis_ref": rain_ref, "outlet_capacities": capacities, "conveyance": net,
        },
    }
