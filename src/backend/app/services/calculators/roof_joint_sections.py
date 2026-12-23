"""Vertical cuts through the eave, ridge, hip, valley and step joints of the frozen roofs.

Every solid comes from one stored source: sheet faces, steel members, ring beams, walls and gutters.
Flashings are proposals of this draft and stay in their own list. Lengths and levels are in mm.
"""
from __future__ import annotations

import math
from typing import Any

from shapely.geometry import LineString, Point, Polygon, box

from app.services.calculators.civil_v2.cz_purlin_dsm import PURLIN_CATALOG
from app.services.calculators.roof_draft_drainage import FLOW_DEPTH, GUTTER_OFFSET, GUTTER_WIDTH, INVERT_BELOW_LIP

Row = dict[str, Any]
Point2 = tuple[float, float]

SHEET_MM = 25.0            # Depth of the sheet profile used by the framing set-out.
FASCIA_BOARD_MM = 16.0
PARALLEL = 0.02
REACH_MM = 5000.0
PIPE_OUTER_MM = 114.0
# Parts of these kinds may touch and must not share the same space.
APART = (("wall", "sheet"), ("ring_beam", "steel"), ("fascia", "steel"), ("gutter", "steel"), ("ring_beam", "sheet"))
WINDOWS = {"eave": (-260.0, 1240.0, -380.0, 560.0), "ridge": (-620.0, 620.0, -560.0, 260.0),
           "hip": (-620.0, 620.0, -560.0, 260.0), "valley": (-620.0, 620.0, -430.0, 390.0),
           "step": (-640.0, 640.0, -430.0, 510.0)}
# Draft laps. The sheet maker must confirm them.
STEP_INSET_MM = 150.0     # Far enough from the end of a joint to meet the wall behind it.
CAP_LAP_MM, TRAY_MM, UPSTAND_MM, WALL_LAP_MM, DRIP_MM = 200.0, 250.0, 150.0, 200.0, 50.0


def _unit(a: Any, b: Any) -> Point2:
    length = math.dist(a[:2], b[:2])
    return (b[0] - a[0]) / length, (b[1] - a[1]) / length


class _Cut:
    """A vertical plane through one plan point. Station 0 is the joint and grows along the direction."""

    def __init__(self, origin: Point2, direction: Point2, level: float, window: tuple[float, float, float, float]) -> None:
        self.origin, self.direction, self.level = origin, direction, level
        self.window = box(window[0], level + window[2], window[1], level + window[3])
        ends = [(origin[0] + direction[0] * s, origin[1] + direction[1] * s) for s in (-REACH_MM, REACH_MM)]
        self.line = LineString(ends)

    def station(self, point: Any) -> float:
        return float((point[0] - self.origin[0]) * self.direction[0] + (point[1] - self.origin[1]) * self.direction[1])

    def aside(self, point: Any) -> float:
        return float((point[0] - self.origin[0]) * self.direction[1] - (point[1] - self.origin[1]) * self.direction[0])

    def crossing(self, a: Any, b: Any) -> tuple[float, float, float] | None:
        """Station, share along a-b and sine of the plan angle where a line passes through the cut."""
        spot = self.line.intersection(LineString([a[:2], b[:2]]))
        if spot.geom_type != "Point":
            return None
        ux, uy = _unit(a, b)
        sine = abs(ux * self.direction[1] - uy * self.direction[0])
        return None if sine <= PARALLEL else (
            self.station((spot.x, spot.y)), math.dist(a[:2], (spot.x, spot.y)) / math.dist(a[:2], b[:2]), sine)

    def clip(self, points: list[Point2]) -> list[list[Point2]]:
        shape = Polygon(points)
        seen = shape.intersection(self.window) if shape.is_valid else Polygon()
        return [[(round(x, 1), round(z, 1)) for x, z in part.exterior.coords[:-1]]
                for part in getattr(seen, "geoms", [seen]) if part.geom_type == "Polygon" and part.area > 1.0]


def _plane_level(vertices: list[Any], x: float, y: float) -> float:
    """Level of a flat face at one plan point."""
    a = vertices[0]
    for b, c in zip(vertices[1:], vertices[2:]):
        u, v = [[q[i] - a[i] for i in range(3)] for q in (b, c)]
        det = u[0] * v[1] - u[1] * v[0]
        if abs(det) > 1.0:
            p, q = x - a[0], y - a[1]
            return float(a[2] + ((p * v[1] - q * v[0]) * u[2] + (q * u[0] - p * u[1]) * v[2]) / det)
    raise ValueError("Roof face has no plan area")


def _sheets(cut: _Cut, planes: list[Row]) -> list[Row]:
    rows = []
    for plane in planes:
        for face in plane["properties"]["solved_geometry"]["faces"]:
            points = face["vertices_mm"]
            seen = cut.line.intersection(Polygon([p[:2] for p in points]))
            for part in getattr(seen, "geoms", [seen]):
                if part.geom_type != "LineString" or part.length <= 1.0:
                    continue
                ends = sorted((cut.station(p), _plane_level(points, *p)) for p in (part.coords[0], part.coords[-1]))
                (s0, z0), (s1, z1) = ends
                rows.append({"kind": "sheet", "id": f"{plane['plane_label']} {face['id']}", "top": ends,
                             "slope": (z1 - z0) / (s1 - s0),
                             "outline": [(s0, z0), (s1, z1), (s1, z1 - SHEET_MM), (s0, z0 - SHEET_MM)]})
    return rows


def _members(cut: _Cut, supports: list[Row], sheets: list[Row]) -> list[Row]:
    rows = []
    for plane in supports:
        for member in plane["members"]:
            section = PURLIN_CATALOG[member["section"]]
            depth, width = float(section.depth_mm), float(section.flange_mm) * int(member["plies"])
            a, b = member["axis_mm"]
            base = {"kind": "steel", "id": member["id"], "role": member["role"], "section": member["section"],
                    "plies": member["plies"], "layer": member["layer"]}
            ux, uy = _unit(a, b)
            if abs(ux * cut.direction[1] - uy * cut.direction[0]) <= PARALLEL:
                if abs(cut.aside(a)) > width / 2 + 1.0:
                    continue
                (s0, z0), (s1, z1) = sorted((cut.station(p), p[2]) for p in (a, b))
                half = depth / 2 * math.hypot(s1 - s0, z1 - z0) / (s1 - s0)
                rows.append({**base, "outline": [(s0, z0 - half), (s1, z1 - half), (s1, z1 + half), (s0, z0 + half)]})
                continue
            spot = cut.crossing(a, b)
            if spot is None:
                continue
            station, share, sine = spot
            level = a[2] + (b[2] - a[2]) * share
            # A purlin follows the slope of the sheet it carries. Other crossing members stand upright.
            over = [r for r in sheets if r["top"][0][0] <= station <= r["top"][1][0]
                    and r["id"].startswith(f"{plane['label']} ")]
            turn = math.atan(over[0]["slope"]) if over and member["layer"] == "purlin" else 0.0
            half_w, half_d = width / sine / 2, depth / 2
            rows.append({**base, "outline": [
                (station + p * math.cos(turn) - q * math.sin(turn), level + p * math.sin(turn) + q * math.cos(turn))
                for p, q in ((-half_w, -half_d), (half_w, -half_d), (half_w, half_d), (-half_w, half_d))]})
    return rows


def _concrete_and_walls(cut: _Cut, geometry: Row, ties: list[Row], tie_width_mm: float) -> list[Row]:
    rows = []
    for tie in ties:
        spot = cut.crossing(tie["start_mm"], tie["end_mm"])
        if spot:
            half = tie_width_mm / 2 / spot[2]
            rows.append({"kind": "ring_beam", "id": tie["code"], "outline": [
                (spot[0] - half, 1000 * tie["bottom_m"]), (spot[0] + half, 1000 * tie["bottom_m"]),
                (spot[0] + half, 1000 * tie["top_m"]), (spot[0] - half, 1000 * tie["top_m"])]})
    top = max(geometry["floors"], key=lambda f: int(f["floor_number"]))
    foot = 1000 * float(top["level_z_m"])
    seen: set[tuple[float, float]] = set()
    for wall in geometry.get("walls") or []:
        if str(wall.get("floor_id")) != str(top["id"]) or not wall.get("height_m") or not wall.get("thickness_m"):
            continue
        a, b = ([1000 * float(wall[f"{end}_{axis}_m"]) for axis in ("x", "y")] for end in ("start", "end"))
        spot = cut.crossing(a, b)
        if spot is None:
            continue
        head, half = foot + 1000 * float(wall["height_m"]), 500 * float(wall["thickness_m"]) / spot[2]
        # Both rooms own a row for a shared wall. One drawn wall is enough.
        if (round(spot[0]), round(head)) in seen:
            continue
        seen.add((round(spot[0]), round(head)))
        rows.append({"kind": "wall", "id": str(wall["id"]), "head_mm": round(head, 1), "outline": [
            (spot[0] - half, foot), (spot[0] + half, foot), (spot[0] + half, head), (spot[0] - half, head)]})
    return rows


def _gutters(cut: _Cut, planes: list[Row]) -> list[Row]:
    rows = []
    for plane in planes:
        props = plane["properties"]
        net = ((props.get("drainage_hydraulics") or {}).get("conveyance") or {})
        grades = {g["id"]: g["endpoint_z_mm"] for g in net.get("gutter_grades") or []}
        for gutter in (props.get("drainage_layout") or {}).get("gutters") or []:
            spot = cut.crossing(*gutter["points_mm"]) if gutter["id"] in grades and len(gutter["points_mm"]) == 2 else None
            if spot is None:
                continue
            low, high = grades[gutter["id"]]
            invert, half = low + (high - low) * spot[1], GUTTER_WIDTH / 2
            rows.append({"kind": "gutter", "id": f"{plane['plane_label']} {gutter['id']}", "station_mm": round(spot[0], 1),
                         "invert_mm": round(invert, 1), "lip_mm": round(invert + INVERT_BELOW_LIP, 1),
                         "water_mm": round(invert + FLOW_DEPTH, 1), "outline": [
                             (spot[0] - half, invert), (spot[0] + half, invert),
                             (spot[0] + half, invert + INVERT_BELOW_LIP), (spot[0] - half, invert + INVERT_BELOW_LIP)]})
    return rows


def _at(sheet: Row, station: float) -> float:
    (s0, z0), _ = sheet["top"]
    return float(z0 + sheet["slope"] * (station - s0))


def _fascia(cut: _Cut, planes: list[Row]) -> list[Row]:
    rows = []
    for plane in planes:
        for face in (plane["properties"].get("edge_trim") or {}).get("faces") or []:
            a, b, _, low = face["vertices_mm"]
            spot = cut.crossing(a, b)
            if spot is None or face["edge_kind"] != "eaves":
                continue
            out = face["outward_normal_xy"]
            inward = 1.0 if out[0] * cut.direction[0] + out[1] * cut.direction[1] < 0 else -1.0
            near, far = sorted((spot[0], spot[0] + inward * FASCIA_BOARD_MM))
            rows.append({"kind": "fascia", "id": f"{plane['plane_label']} {face['id']}",
                         "outline": [(near, low[2]), (far, low[2]), (far, a[2] - SHEET_MM), (near, a[2] - SHEET_MM)]})
    return rows


def _near(members: list[Row], a: Any, b: Any, faces: set[str]) -> Point2:
    """Foot on edge a-b of the drawn rafter closest to its middle, or the middle itself."""
    edge = LineString([a[:2], b[:2]])
    spots = []
    for member in members:
        if member["layer"] != "rafter" or (faces and member["group"] not in faces):
            continue
        rafter = LineString([p[:2] for p in member["axis_mm"]])
        for end in rafter.coords:
            if edge.distance(Point(end)) <= 30.0:
                spots.append(edge.project(Point(end), normalized=True))
    share = min(spots, key=lambda v: (round(abs(v - 0.5), 6), v)) if spots else 0.5
    spot = edge.interpolate(share, normalized=True)
    return spot.x, spot.y


def roof_sections(geometry: Row, supports: list[Row], ties: list[Row], joints: list[Row], tie_width_mm: float) -> list[Row]:
    """One cut for every kind of edge that exists on each roof."""
    planes = geometry["ancillary_geometry"]["roof_planes"]
    drawn = {p["label"]: p for p in supports}
    cuts: list[tuple[str, str, _Cut, Row | None]] = []

    def add(kind: str, label: str, spot: Point2, direction: Point2, level: float, joint: Row | None = None) -> None:
        cuts.append((kind, label, _Cut(spot, direction, level, WINDOWS[kind]), joint))

    for plane in planes:
        label, solved = str(plane["plane_label"]), plane["properties"]["solved_geometry"]
        if label not in drawn:
            continue
        members = drawn[label]["members"]
        eave = max(solved["eaves"], key=lambda e: (round(math.dist(*e), 1), *e[0], *e[1]))
        middle = Point((eave[0][0] + eave[1][0]) / 2, (eave[0][1] + eave[1][1]) / 2)
        owner = min(solved["faces"], key=lambda f: Polygon([p[:2] for p in f["vertices_mm"]]).distance(middle))
        fall = owner["fall_direction_xy"]
        add("eave", label, _near(members, eave[0], eave[1], set()), (-fall[0], -fall[1]), eave[0][2])
        lines = {"ridge": solved.get("ridges") or [], "hip": solved.get("hips") or [],
                 "valley": [m["axis_mm"] for m in members if m["role"] == "valley"]}
        for kind, edges in lines.items():
            if not edges:
                continue
            a, b = max(edges, key=lambda e: (round(math.dist(*e), 1), *e[0], *e[1]))
            ux, uy = _unit(a, b)
            spot = _near(members, a, b, set()) if kind == "ridge" else ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            face = next(f for f in solved["faces"] if Polygon([p[:2] for p in f["vertices_mm"]]).distance(Point(spot)) <= 1.0)
            add(kind, label, spot, (-uy, ux), _plane_level(face["vertices_mm"], *spot))
    solved_by = {str(p["plane_label"]): p["properties"]["solved_geometry"] for p in planes}
    for joint in joints:
        lower = solved_by[joint["lower"]]
        a, b = joint["low_end_mm"], joint["high_end_mm"]
        ux, uy = _unit(a, b)
        # Stand near the end with the smallest step, where a flashing has the least room.
        spot = (a[0] + ux * STEP_INSET_MM, a[1] + uy * STEP_INSET_MM)
        centre = Polygon([p[:2] for p in lower["boundary_mm"]]).centroid
        toward = (-uy, ux) if (centre.x - spot[0]) * -uy + (centre.y - spot[1]) * ux < 0 else (uy, -ux)
        face = min(lower["faces"], key=lambda f: Polygon([p[:2] for p in f["vertices_mm"]]).distance(Point(spot)))
        add("step", f"{joint['upper']} / {joint['lower']}", spot, toward, _plane_level(face["vertices_mm"], *spot), joint)

    sections: list[Row] = []
    for kind, label, cut, cut_joint in cuts:
        sheets = _sheets(cut, planes)
        parts = [*sheets, *_members(cut, supports, sheets), *_concrete_and_walls(cut, geometry, ties, tie_width_mm),
                 *_gutters(cut, planes), *_fascia(cut, planes)]
        shown = [{**{k: v for k, v in part.items() if k not in {"outline", "top"}}, "outlines": clipped}
                 for part in parts if (clipped := cut.clip(part["outline"]))]
        measured = _measures(kind, cut, shown, sheets, cut_joint)
        sections.append({
            "number": len(sections) + 1, "kind": kind, "roof": label, "level_mm": round(cut.level, 1),
            "origin_mm": [round(v, 1) for v in cut.origin], "direction_xy": [round(v, 6) for v in cut.direction],
            "window": [round(v, 1) for v in cut.window.bounds], "parts": shown,
            "clashes": _clashes(shown), "flashings": _flashings(kind, sheets), "water": _water(cut, sheets), **measured})
    return sections


def _clashes(parts: list[Row]) -> list[Row]:
    """Pairs that share space in the cut, with the smaller side of the shared area."""
    solids = [(p, Polygon(o)) for p in parts for o in p["outlines"]]
    rows = []
    for first, second in APART:
        for a, shape_a in solids:
            for b, shape_b in solids:
                if (a["kind"], b["kind"]) != (first, second):
                    continue
                shared = shape_a.intersection(shape_b)
                if shared.is_empty or shared.area < 10.0:
                    continue
                x0, z0, x1, z1 = shared.bounds
                rows.append({"kinds": [first, second], "ids": [a["id"], b["id"]],
                             "overlap_mm": [round(x1 - x0, 1), round(z1 - z0, 1)]})
    return rows


def _beside(sheets: list[Row], side: int) -> Row | None:
    """The sheet that starts at the joint on one side of it."""
    rows = [r for r in sheets if (r["top"][0][0] if side > 0 else -r["top"][1][0]) <= 60.0
            and (r["top"][1][0] if side > 0 else -r["top"][0][0]) > 60.0]
    return min(rows, key=lambda r: abs(_at(r, 0.0)), default=None) if rows else None


def _flashings(kind: str, sheets: list[Row]) -> list[Row]:
    """Proposed covers as open lines. None of them is priced or designed yet."""
    left, right = _beside(sheets, -1), _beside(sheets, 1)
    if kind == "eave" and right:
        lip = _at(right, 0.0)
        return [{"name": "แผ่นปิดชายคากันน้ำย้อน", "line": [
            (WALL_LAP_MM, _at(right, WALL_LAP_MM) - SHEET_MM - 4), (0.0, lip - SHEET_MM - 4), (-DRIP_MM, lip - SHEET_MM - 12)]}]
    if kind in {"ridge", "hip"} and left and right:
        top = max(_at(left, 0.0), _at(right, 0.0)) + 12
        return [{"name": "ครอบสันและแผ่นปิดลอนใต้ครอบ", "line": [
            (-CAP_LAP_MM, _at(left, -CAP_LAP_MM) + 12), (0.0, top), (CAP_LAP_MM, _at(right, CAP_LAP_MM) + 12)]}]
    if kind == "valley" and left and right:
        low = min(_at(left, 0.0), _at(right, 0.0)) - SHEET_MM - 6
        return [{"name": "รางตะเข้ใต้แผ่นมุงสองผืน", "line": [
            (-TRAY_MM, _at(left, -TRAY_MM) - SHEET_MM - 6), (0.0, low), (TRAY_MM, _at(right, TRAY_MM) - SHEET_MM - 6)]}]
    if kind == "step" and left:
        near = _at(left, 0.0)
        return [{"name": "แผ่นปิดรอยต่อผนังพร้อมปีกทับ", "line": [
            (0.0, near + UPSTAND_MM), (0.0, near + 8), (-WALL_LAP_MM, _at(left, -WALL_LAP_MM) + 8)]}]
    return []


def _water(cut: _Cut, sheets: list[Row]) -> list[list[Point2]]:
    """Downhill arrows on top of every sheet in the window."""
    x0, _, x1, _ = cut.window.bounds
    arrows = []
    for sheet in sheets:
        first, last = max(sheet["top"][0][0], x0), min(sheet["top"][1][0], x1)
        if last - first < 250.0 or abs(sheet["slope"]) < 1e-6:
            continue
        middle = (first + last) / 2
        ends = [middle - 90.0, middle + 90.0]
        if sheet["slope"] > 0:
            ends.reverse()
        line = [(round(s, 1), round(_at(sheet, s) + 45.0, 1)) for s in ends]
        if all(cut.window.contains(Point(p)) for p in line):
            arrows.append(line)
    return arrows


def _measures(kind: str, cut: _Cut, parts: list[Row], sheets: list[Row], joint: Row | None) -> Row:
    if kind == "eave":
        gutter = next((p for p in parts if p["kind"] == "gutter"), None)
        # The eave steel stands across the eave line. The downpipe drops beside it.
        steel = [-min(x for o in p["outlines"] for x, _ in o) for p in parts if p.get("role") == "eave"]
        return {"gutter": gutter and {
            "id": gutter["id"], "centre_from_eave_mm": -gutter["station_mm"], "invert_mm": gutter["invert_mm"],
            "lip_below_sheet_mm": round(cut.level - gutter["lip_mm"], 1),
            "water_below_sheet_mm": round(cut.level - gutter["water_mm"], 1),
            "pipe_to_steel_mm": round(GUTTER_OFFSET - PIPE_OUTER_MM / 2 - max(steel), 1) if steel else None}}
    if kind == "step" and joint:
        lower, upper = _beside(sheets, -1), _beside(sheets, 1)
        wall = next((p for p in parts if p["kind"] == "wall"), None)
        rise = _at(upper, 0.0) - _at(lower, 0.0) if lower and upper else None
        return {"step_mm": rise and round(rise, 1), "least_clear_mm": round(joint["step_mm"][0] - SHEET_MM, 1),
                "upstand_fits": joint["step_mm"][0] - SHEET_MM >= UPSTAND_MM,
                "wall_head_mm": wall and wall["head_mm"]}
    return {}
