"""Draft gutters, downpipes and ground pits for the eaves of a frozen roof.

Flow comes from the roof face area and a stated rainfall. Capacities come from Manning's formula and
a weir at the outlet. The connection to the public drain is not designed here.
"""

from __future__ import annotations

import math
from typing import Any

from app.services.calculators.roof_draft_design import BASIS, DraftRoofError

RULE = "muji_eave_end_v2"
GUTTER_WIDTH = 130.0
GUTTER_OFFSET = GUTTER_WIDTH / 2
LIP_ABOVE_EAVE = 60.0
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


def eave_end_declaration(
    roof: dict[str, Any], away_from: tuple[float, float], columns: list[dict[str, Any]], diameter_mm: float,
) -> dict[str, Any]:
    """Select one outlet at the free end of every gutter and route it to a pit clear of the footing."""
    solved, trim = roof["properties"]["solved_geometry"], roof["properties"]["edge_trim"]
    fascias = {tuple(sorted((round(p[0], 3), round(p[1], 3)) for p in row["vertices_mm"][:2])): row["id"]
               for row in trim["faces"] if row["edge_kind"] == "eaves"}
    pipe, gutter = _pipe_capacity(diameter_mm), _gutter_capacity()
    pipe_ref = f"Manning full bore, PVC {diameter_mm:g} mm, fall 1:100, n {BASIS['pvc_manning_n']}; draft lower bound"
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
        start, end = _face_eave(face, solved["eaves"])
        fx, fy = face["fall_direction_xy"]
        ends = sorted(([p[0], p[1]] for p in (start, end)), key=lambda p: -math.dist(p, away_from))
        near, far = ends
        outlet = [round(near[0] + fx * GUTTER_OFFSET, 3), round(near[1] + fy * GUTTER_OFFSET, 3)]
        outlets[identity] = [outlet, diameter_mm, GUTTER_OFFSET]
        length = math.dist(near, far)
        high = round(start[2] + LIP_ABOVE_EAVE - INVERT_BELOW_LIP, 3)
        low = round(high - length * GUTTER_FALL - 0.1, 3)
        gid, oid = f"G-{identity}", f"DP-{identity}"
        drop, shoe, pit = f"RW-{identity}-A", f"RW-{identity}-B", f"RAIN-PIT-{roof['plane_label']}-{identity}"
        column = min(columns, key=lambda c: (math.dist((c["x_mm"], c["y_mm"]), outlet), c["id"]))
        centre = (column["x_mm"], column["y_mm"])
        along = [(near[i] - far[i]) / length for i in (0, 1)]
        if math.dist(centre, outlet) > NECK_REACH:
            # Swan neck under the eave back to the outer face of the corner column.
            side = column["width_mm"] / 2 + WALL_GAP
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
        reach = PIT_DISTANCE - sum((foot[i] - centre[i]) * away[i] for i in (0, 1))
        target = [round(foot[0] + away[0] * reach, 3), round(foot[1] + away[1] * reach, 3), PIT_Z]
        path.append(target)
        step = math.ceil((length - 200.0) / BRACKET_SPACING)
        key = tuple(sorted((round(p[0], 3), round(p[1], 3)) for p in (start, end)))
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
    return {
        "schema": "scaffold.roof_eave_drainage_draft/1", "outlets": outlets,
        "hydraulics": {
            "rainfall_intensity_mm_h": BASIS["rainfall_mm_h"], "runoff_coeff": BASIS["runoff"],
            "basis_ref": BASIS["rain_source"], "outlet_capacities": capacities, "conveyance": net,
        },
    }
