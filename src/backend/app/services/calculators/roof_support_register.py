"""Layers, numbers and supports of the drawn roof framing, read from one frozen Run.

The register measures what the drawn members really meet: a concrete tie beam, a column, another
member, or nothing. It never moves a member and never approves a joint. Lengths are in mm, levels
of beams and columns in m, as in the stored sources.
"""
from __future__ import annotations

import math
from collections import Counter
from itertools import combinations
from typing import Any

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import polygonize, unary_union

from app.services.calculators.civil_v2.cz_purlin_dsm import PURLIN_CATALOG
from app.services.calculators.roof_joint_sections import roof_sections
from app.services.calculators.roof_structure import KEY as STRUCTURE
from app.services.opening_register import classify_openings, opening_marks, opening_schedule_type

Row = dict[str, Any]
Point2 = tuple[float, float]

# The 3D model draws the preliminary ring beam with this section and its top at the eave level.
TIE_WIDTH_M, TIE_DEPTH_M = 0.15, 0.30
CONCRETE_KN_M3 = 24.0
TOUCH_MM = 1.0
SEAT_MM = 10.0       # A larger gap under a rafter needs a stub or packer.
PACKED_MM = 30.0     # Plate, levelling nuts and grout of a designed seat fill up to this.
FRAMED_MM = 30.0     # An end cut beside a 50 mm flange stops this close to the axis of its carrier.
HINGE_MM = 15.0      # Two rafters that meet at the ridge keep a 10 mm joint.
BEAR_MM = 300.0      # A beam further below than its own depth is only crossed, not a bearing.
JOINT_MM = 100.0     # Roof edges closer than this in plan form one joint.
LAYERS = ("support", "rafter", "purlin")


def layer_of(role: str) -> str:
    return "purlin" if "purlin" in role else "rafter" if "rafter" in role else "support"


def _faces(planes: list[Row]) -> list[tuple[Polygon, float]]:
    rows = []
    for plane in planes:
        solved = (plane.get("properties") or {}).get("solved_geometry") or {}
        for face in solved.get("faces") or []:
            points = [[float(v) / 1000 for v in p] for p in face["vertices_mm"]]
            rows.append((Polygon([p[:2] for p in points]), min(p[2] for p in points)))
    return rows


def top_columns(geometry: Row) -> list[Row]:
    """Columns of the last storey that can carry the roof. Terrace curb stubs stop at the parapet."""
    ancillary = geometry["ancillary_geometry"]
    top = max(int(f["floor_number"]) for f in geometry["floors"])
    return [{
        "id": str(c["id"]), "code": str(c["column_label"]), "x_mm": 1000 * float(c["x_m"]),
        "y_mm": 1000 * float(c["y_m"]), "width_mm": 1000 * float(c["section_width_m"]),
        "depth_mm": 1000 * float(c["section_depth_m"]),
        "top_m": round(float(c["z_bottom_m"]) + float(c["height_m"]), 4),
    } for c in ancillary.get("columns_v2") or [] if int(c["floor_number"]) == top
        and not (c.get("properties") or {}).get("terrace_curb_stub")]


def roof_tie_beams(geometry: Row) -> list[Row]:
    """Repeat the ring-beam rule of the 3D model with its RB codes, and name the column at each end."""
    ancillary = geometry["ancillary_geometry"]
    if ancillary.get(STRUCTURE):
        return _designed_ties(ancillary[STRUCTURE], top_columns(geometry))
    planes = ancillary.get("roof_planes") or []
    main = [p for p in planes if str(p.get("plane_label") or "").upper() != "R2-CARPORT"] or planes
    faces = _faces(main)
    beams = ancillary.get("beams_v2") or []
    if not faces or not beams:
        return []
    top_floor = max(int(f["floor_number"]) for f in geometry["floors"])
    top_m = round(min(level for _, level in faces), 4)
    stubs = {str(c["id"]) for c in ancillary.get("columns_v2") or []
             if (c.get("properties") or {}).get("terrace_curb_stub")}
    columns = top_columns(geometry)
    result = []
    storey = [b for b in beams if int(b["floor_number"]) == top_floor]
    for number, beam in enumerate(storey, start=1):
        start, end = ((float(beam[f"{side}_x_m"]), float(beam[f"{side}_y_m"])) for side in ("start", "end"))
        middle = Point((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
        # A stair beam rests on other beams, so no column carries a tie above it.
        if beam.get("role") or stubs & {str(v) for v in beam.get("storey_column_ids") or []}:
            continue
        if not any(shape.buffer(0.06).contains(middle) for shape, _ in faces):
            continue
        ends = []
        for x, y in (start, end):
            hit = [c for c in columns if math.dist((x * 1000, y * 1000), (c["x_mm"], c["y_mm"])) <= TOUCH_MM]
            ends.append(hit[0] if hit else None)
        length = math.dist(start, end)
        clear = length - sum((c["width_mm"] if abs(end[0] - start[0]) > abs(end[1] - start[1]) else c["depth_mm"]) / 2000
                             for c in ends if c)
        result.append({
            "code": f"RB-{number:02d}", "beam_id": str(beam["id"]), "floor_beam": str(beam["beam_code"]),
            "start_mm": (start[0] * 1000, start[1] * 1000), "end_mm": (end[0] * 1000, end[1] * 1000),
            "length_m": round(length, 4), "clear_m": round(clear, 4), "top_m": top_m,
            "width_m": TIE_WIDTH_M, "depth_m": TIE_DEPTH_M,
            "bottom_m": round(top_m - TIE_DEPTH_M, 4), "columns": [c["code"] if c else None for c in ends],
            # A column that stops under the beam top has to be raised to receive it.
            "column_short_mm": [round(1000 * (top_m - c["top_m"]), 1) if c and c["top_m"] < top_m else 0.0 for c in ends],
            "concrete_m3": round(clear * TIE_WIDTH_M * TIE_DEPTH_M, 4),
        })
    return result


def _designed_ties(structure: Row, columns: list[Row]) -> list[Row]:
    """The same rows from the designed ring beams of a Run that froze its roof structure."""
    heads = {c["id"]: c["top_m"] for c in columns}
    rows = []
    for ring in structure["ring_beams"]:
        design, top_m = ring["design"], round(ring["top_mm"] / 1000, 4)
        width, depth, clear = design["width_mm"] / 1000, design["depth_mm"] / 1000, ring["clear_mm"] / 1000
        rows.append({
            "code": ring["code"], "beam_id": ring["beam_id"] or ring["code"], "floor_beam": ring["floor_beam"],
            "start_mm": tuple(ring["start_mm"]), "end_mm": tuple(ring["end_mm"]), "length_m": round(ring["length_mm"] / 1000, 4),
            "clear_m": round(clear, 4), "top_m": top_m, "width_m": width, "depth_m": depth, "bottom_m": round(top_m - depth, 4),
            "columns": list(ring["columns"]),
            "column_short_mm": [round(max(0.0, 1000 * (top_m - heads[key])), 1) for key in ring["column_ids"]],
            "concrete_m3": round(clear * width * depth, 4), "design": design, "dead_kn": ring["dead_kn"],
        })
    return rows


class _Bar:
    """One drawn member with its level at any plan point on its axis."""

    def __init__(self, row: Row, depth_mm: float, group: str) -> None:
        self.row, self.depth, self.group = row, depth_mm, group
        self.id, self.role = str(row["id"]), str(row["role"])
        self.a, self.b = ([float(v) for v in p] for p in row["axis_mm"])
        self.line = LineString([self.a[:2], self.b[:2]])
        if self.line.length < TOUCH_MM:
            raise ValueError(f"Roof member {self.id} has no plan length")
        self.cos = float(self.line.length) / math.dist(self.a, self.b)

    def axis_z(self, point: Point2) -> float:
        share = float(self.line.project(Point(point)) / self.line.length)
        return float(self.a[2] + (self.b[2] - self.a[2]) * share)

    def under(self, point: Point2) -> float:
        return self.axis_z(point) - self.depth / 2 / self.cos

    def over(self, point: Point2) -> float:
        return self.axis_z(point) + self.depth / 2 / self.cos

    def around(self, point: Point2, half: float) -> list[Point2]:
        at = self.line.project(Point(point))
        spots = (self.line.interpolate(max(0.0, at - half)), self.line.interpolate(min(self.line.length, at + half)))
        return [(p.x, p.y) for p in spots]

    @property
    def ends(self) -> list[Point2]:
        return [(self.a[0], self.a[1]), (self.b[0], self.b[1])]


def _cross(first: LineString, second: LineString) -> Point2 | None:
    hit = first.intersection(second)
    if hit.geom_type == "Point":
        return hit.x, hit.y
    # Ends that stop on the other axis can miss it by a rounding step.
    for x, y in (first.coords[0], first.coords[-1]):
        if second.distance(Point(x, y)) <= TOUCH_MM:
            return x, y
    return None


def _rest(kind: str, on: str, spot: Point2, gap_mm: float | None, under_mm: float | None = None) -> Row:
    return {"kind": kind, "on": on, "x_mm": round(spot[0], 1), "y_mm": round(spot[1], 1),
            "gap_mm": None if gap_mm is None else round(gap_mm, 1) + 0.0,
            "under_m": None if under_mm is None else round(under_mm / 1000, 4)}


def _group(member: Row) -> str:
    if member.get("face"):
        return str(member["face"])
    return str(member["id"]).split("-")[1][:1]


def _spans(bar: _Bar, rests: list[Row]) -> tuple[list[float], list[float]]:
    """Clear spans between the bearings and the free length past the first and the last of them."""
    spots = sorted(bar.line.project(Point(r["x_mm"], r["y_mm"])) / bar.cos for r in rests)
    stations = [s for i, s in enumerate(spots) if not i or s - spots[i - 1] > 50.0]
    if not stations:
        return [], []
    length = bar.line.length / bar.cos
    return ([round(b - a, 1) for a, b in zip(stations, stations[1:])],
            [round(max(0.0, stations[0]), 1), round(max(0.0, length - stations[-1]), 1)])


def plane_supports(plane: Row, design: Row, ties: list[Row], columns: list[Row], structure: Row | None = None) -> Row:
    """Bind every end of one roof plane to what it meets. ``structure`` holds the designed posts of a new Run."""
    held = {p["code"]: p for p in (structure or {}).get("posts") or [] if p["on"]}
    on_column = {(key, p["on"]) for p in held.values() if p["kind"] == "column" for key in p["members"]}
    bars = [_Bar(m, float(PURLIN_CATALOG[m["section"]].depth_mm), _group(m)) for m in design["members"]]
    if len({b.id for b in bars}) != len(bars):
        raise ValueError("Roof member numbers repeat")
    by_layer = {name: [b for b in bars if layer_of(b.role) == name] for name in LAYERS}
    tie_lines = {t["code"]: LineString([t["start_mm"], t["end_mm"]]) for t in ties}
    heads = {c["code"]: box(c["x_mm"] - c["width_mm"] / 2, c["y_mm"] - c["depth_mm"] / 2,
                            c["x_mm"] + c["width_mm"] / 2, c["y_mm"] + c["depth_mm"] / 2) for c in columns}
    tops = {c["code"]: 1000 * c["top_m"] for c in columns}
    nodes = (design.get("load_transfer") or {}).get("node_posts") or []
    steep = float(plane["properties"]["solved_geometry"]["inputs"]["slope_deg"])
    normal = math.cos(math.radians(steep))
    half_ties = {t["code"]: 500 * t["width_m"] for t in ties}

    def on_ties(bar: _Bar) -> list[Row]:
        rows = []
        for tie in ties:
            spot = _cross(bar.line, tie_lines[tie["code"]])
            if spot is not None:
                under = min(bar.under(p) for p in bar.around(spot, half_ties[tie["code"]]))
                gap = under - 1000 * tie["top_m"]
                if gap <= BEAR_MM:
                    rows.append(_rest("tie_beam", tie["code"], spot, gap, under))
        return rows

    def beside_columns(bar: _Bar) -> list[Row]:
        """An end cut at a column face. The gap is positive where the column stops below the member."""
        rows = []
        for spot in bar.ends:
            for code, head in heads.items():
                if head.distance(Point(spot)) <= 5.0 and not head.contains(Point(spot)):
                    rows.append(_rest("column_face", code, spot, bar.under(spot) - tops[code], bar.under(spot)))
        return rows

    rests: dict[str, list[Row]] = {}
    for bar in by_layer["rafter"]:
        rows = on_ties(bar) + beside_columns(bar)
        for carrier in by_layer["support"]:
            spot = _cross(bar.line, carrier.line)
            if spot is None:
                continue
            level = carrier.a[2] == carrier.b[2] and carrier.role not in {"eave", "ridge"}
            if level:
                half = PURLIN_CATALOG[carrier.row["section"]].flange_mm * int(carrier.row["plies"]) / 2
                under = min(bar.under(p) for p in bar.around(spot, half))
                rows.append(_rest("member", carrier.id, spot, under - carrier.over(spot), under))
            else:
                rows.append(_rest("member", carrier.id, spot, None))
        for other in by_layer["rafter"]:
            if other.group != bar.group and any(math.dist(p, q) <= HINGE_MM for p in bar.ends for q in other.ends):
                spot = min(bar.ends, key=lambda p: min(math.dist(p, q) for q in other.ends))
                rows.append(_rest("hinge", other.id, spot, None))
        rests[bar.id] = rows
    for bar in by_layer["support"]:
        rows = beside_columns(bar)
        for code, head in heads.items():
            centre = (head.centroid.x, head.centroid.y)
            if bar.line.distance(Point(centre)) <= TOUCH_MM:
                under = min(bar.under(p) for p in bar.around(centre, 100.0))
                rows.append(_rest("column", code, centre, under - tops[code], under))
        for node in nodes:
            if bar.id in node["source_member_ids"]:
                rows.append(_rest("node", node["id"], (node["x_mm"], node["y_mm"]), None))
        if bar.role == "eave":
            rows += [_rest("member", r.id, spot, None) for r in by_layer["rafter"]
                     for spot in r.ends if bar.line.distance(Point(spot)) <= TOUCH_MM]
            rows += [_rest("member", h.id, spot, None) for h in by_layer["support"] if h.role in {"hip", "valley"}
                     for spot in bar.ends if any(math.dist(spot, tip) <= TOUCH_MM for tip in h.ends)]
        if "ledger" in bar.role:
            for tie in ties:
                side = tie_lines[tie["code"]]
                if side.distance(bar.line) <= half_ties[tie["code"]] + FRAMED_MM and side.length > bar.line.length:
                    middle = bar.line.interpolate(0.5, normalized=True)
                    spot = (middle.x, middle.y)
                    # Height of the ledger that has no concrete behind it.
                    rows.append(_rest("beam_face", tie["code"], spot, bar.over(spot) - 1000 * tie["top_m"], bar.under(spot)))
        rests[bar.id] = rows
    for bar in by_layer["purlin"]:
        rows = beside_columns(bar)
        for carrier in [*by_layer["rafter"], *by_layer["support"]]:
            framed = "canopy" in bar.role
            if framed and "rafter" not in carrier.role:
                continue
            if not framed and carrier.role == "ridge_side_beam":
                continue
            spot = _cross(bar.line, carrier.line)
            if spot is not None and (framed or layer_of(carrier.role) == "support" or carrier.group == bar.group):
                gap = (bar.axis_z(spot) - carrier.axis_z(spot)) * normal - (bar.depth + carrier.depth) / 2
                rows.append(_rest("member", carrier.id, spot, gap if layer_of(carrier.role) == "rafter" else None))
            elif framed:
                near = [p for p in bar.ends if carrier.line.distance(Point(p)) <= FRAMED_MM]
                rows += [_rest("member", carrier.id, p, None) for p in near]
        rests[bar.id] = rows

    seat = PACKED_MM if structure else SEAT_MM
    members, open_items = [], []
    for bar in bars:
        found = rests[bar.id]
        needed = 1 if any(r["kind"] == "beam_face" for r in found) else 2
        spans, free = _spans(bar, found)
        members.append({
            "id": bar.id, "layer": layer_of(bar.role), "role": bar.role, "group": bar.group,
            "section": str(bar.row["section"]), "plies": int(bar.row["plies"]),
            "length_mm": float(bar.row["length_mm"]), "axis_mm": bar.row["axis_mm"], "rests": found,
            "spans_mm": spans, "free_ends_mm": free,
            "held": len({(r["kind"], r["on"]) for r in found}) >= needed,
        })
        # A concrete head inside a member is a clash at any role, also where no support was assumed.
        for code, head in heads.items():
            half = PURLIN_CATALOG[bar.row["section"]].flange_mm * int(bar.row["plies"]) / 2
            inside = bar.line.buffer(half, cap_style=2).intersection(head)
            if inside.area <= 1.0:
                continue
            under = min(bar.under((x, y)) for x, y in inside.exterior.coords)
            if tops[code] - under > TOUCH_MM:
                open_items.append({"code": "column_in_member", "id": bar.id, "on": code,
                                   "value_mm": round(tops[code] - under, 1), "level_m": round(under / 1000, 4)})
    for member in members:
        if not member["held"]:
            open_items.append({"code": "no_support", "id": member["id"], "on": "", "value_mm": None, "level_m": None})
        for rest in member["rests"]:
            if rest["kind"] == "tie_beam" and rest["gap_mm"] > seat:
                code = "stub_needed"
            elif rest["kind"] == "tie_beam" and rest["gap_mm"] < -TOUCH_MM:
                code = "beam_in_member"
            elif rest["kind"] == "column_face" and rest["gap_mm"] > 0:
                code = "above_column"
            elif rest["kind"] == "beam_face" and rest["gap_mm"] > TOUCH_MM:
                code = "ledger_above_beam"
            elif rest["kind"] == "column" and rest["gap_mm"] > seat and (member["id"], rest["on"]) not in on_column:
                code = "post_needed"
            else:
                continue
            open_items.append({"code": code, "id": member["id"], "on": rest["on"], "value_mm": rest["gap_mm"],
                               "level_m": rest["under_m"]})
        if member["layer"] == "rafter" and member["role"] == "rafter" and not any(
                r["kind"] == "tie_beam" for r in member["rests"]):
            open_items.append({"code": "no_tie_beam", "id": member["id"], "on": "", "value_mm": None, "level_m": None})
    posts = []
    for node in nodes:
        spot = Point(node["x_mm"], node["y_mm"])
        under_beam = [held[node["id"]]["on"]] if node["id"] in held else [
            t["code"] for t in ties if tie_lines[t["code"]].distance(spot) <= half_ties[t["code"]]]
        meets = [b for b in by_layer["support"] if b.id in node["source_member_ids"]]
        low = min(b.under((spot.x, spot.y)) for b in meets)
        posts.append({"id": node["id"], "x_mm": node["x_mm"], "y_mm": node["y_mm"], "members": node["source_member_ids"],
                      "top_m": round(low / 1000, 4), "beam": under_beam[0] if under_beam else None,
                      "actions_kn": node["actions_kn"]})
        if not under_beam:
            open_items.append({"code": "post_without_beam", "id": node["id"], "on": "", "value_mm": None,
                               "level_m": round(low / 1000, 4)})
    return {"plane_id": str(plane["id"]), "label": str(plane.get("plane_label") or "R"),
            "boundary_mm": plane["properties"]["solved_geometry"]["boundary_mm"], "steel_kg": float(design["steel_kg"]),
            "members": members, "posts": posts, "open": open_items, "groups": _groups(members)}


def _groups(members: list[Row]) -> list[Row]:
    """Numbered sets of equal members on one face: count, spacing across their run, lengths."""
    sets: dict[tuple[str, str, str, str, int], list[Row]] = {}
    for m in members:
        sets.setdefault((m["layer"], m["group"], m["role"], m["section"], m["plies"]), []).append(m)
    rows = []
    for (layer, group, role, section, plies), items in sets.items():
        first = items[0]["axis_mm"]
        along_x = abs(first[1][0] - first[0][0]) > abs(first[1][1] - first[0][1])
        spots = sorted({round(m["axis_mm"][0][1 if along_x else 0], 1) for m in items})
        steps = [b - a for a, b in zip(spots, spots[1:])]
        lengths = [m["length_mm"] for m in items]
        rows.append({"layer": layer, "group": group, "role": role, "section": section, "plies": plies,
                     "ids": [m["id"] for m in items], "count": len(items), "lines": len(spots),
                     "spacing_mm": [round(min(steps), 1), round(max(steps), 1)] if steps and layer != "support" else None,
                     "length_mm": [min(lengths), max(lengths)], "total_m": round(sum(lengths) * plies / 1000, 3)})
    return sorted(rows, key=lambda r: (LAYERS.index(r["layer"]), r["group"], r["role"]))


def _ring(ties: list[Row], columns: list[Row]) -> Row:
    """Continuity of the concrete ring and the self-weight that each column would receive."""
    lines = [LineString([t["start_mm"], t["end_mm"]]) for t in ties]
    cells = unary_union(list(polygonize(unary_union(lines)))) if lines else Polygon()
    touching = {c["code"]: [t["code"] for t in ties if c["code"] in t["columns"]] for c in columns}
    weights = {c["code"]: round(sum(t["concrete_m3"] * CONCRETE_KN_M3 / 2 for t in ties
                                    for code in t["columns"] if code == c["code"]), 2) for c in columns}
    return {"closed": bool(lines) and all(cells.buffer(TOUCH_MM).covers(line) for line in lines),
            "free_ends": [t["code"] for t in ties if None in t["columns"]],
            "loose_columns": [code for code, beams in touching.items() if len(beams) < 2],
            "column_weight_kn": weights, "concrete_m3": round(sum(t["concrete_m3"] for t in ties), 4),
            "formwork_m2": round(sum(t["clear_m"] * (t["width_m"] + 2 * t["depth_m"]) for t in ties), 3),
            "weight_kn": round(sum(t["concrete_m3"] for t in ties) * CONCRETE_KN_M3, 2)}


def openings_under_ring(geometry: Row, ties: list[Row]) -> list[Row]:
    """Clear height between the head of each opening of the last storey and the ring beam over it."""
    top = max(geometry["floors"], key=lambda f: int(f["floor_number"]))
    walls = {str(w["id"]): w for w in geometry.get("walls") or []}
    sources = classify_openings(geometry.get("openings") or [], geometry.get("rooms") or [])
    types = [opening_schedule_type(o) for o in sources]
    marks = opening_marks([t for t in types if t])
    rows = []
    for opening, kind in zip(sources, types, strict=True):
        wall = walls.get(str(opening.get("wall_segment_id")))
        if (wall is None or str(opening.get("floor_id")) != str(top["id"])
                or opening.get("position_along_wall_m") is None or opening.get("height_m") is None):
            continue
        line = LineString([(1000 * float(wall[f"{end}_x_m"]), 1000 * float(wall[f"{end}_y_m"])) for end in ("start", "end")])
        first = 1000 * float(opening["position_along_wall_m"])
        gap = LineString([line.interpolate(first), line.interpolate(first + 1000 * float(opening["width_m"]))])
        head = float(top["level_z_m"]) + float(opening.get("sill_height_m") or 0) + float(opening["height_m"])
        for tie in ties:
            reach = 1000 * (tie["width_m"] + float(wall.get("thickness_m") or 0)) / 2
            over = LineString([tie["start_mm"], tie["end_mm"]]).buffer(reach, cap_style="flat")
            if gap.length and over.intersection(gap).length > gap.length / 2:
                rows.append({"id": str(opening["id"]), "code": marks[kind] if kind else "ช่องเปิด", "beam": tie["code"],
                             "head_m": round(head, 4), "clear_mm": round(1000 * (tie["bottom_m"] - head), 1)})
    return sorted(rows, key=lambda r: (r["code"], r["beam"], r["id"]))


def roof_joints(roof_planes: list[Row]) -> list[Row]:
    """Edges where two roofs meet in plan, with the height of the upper roof above the lower one along the joint."""
    edges: dict[str, list[tuple[LineString, Any]]] = {}
    for plane in roof_planes:
        faces = ((plane.get("properties") or {}).get("solved_geometry") or {}).get("faces") or []
        sides = [(p, q) for f in faces for p, q in zip(f["vertices_mm"], [*f["vertices_mm"][1:], f["vertices_mm"][0]])]
        count = Counter(frozenset((tuple(p), tuple(q))) for p, q in sides)
        edges[str(plane.get("plane_label") or "R")] = [
            (LineString([p[:2], q[:2]]), (p, q)) for p, q in sides if count[frozenset((tuple(p), tuple(q)))] == 1]

    def level(line: LineString, ends: Any, spot: Point) -> float:
        return float(ends[0][2] + (ends[1][2] - ends[0][2]) * line.project(spot, normalized=True))

    joints = []
    for (name_a, sides_a), (name_b, sides_b) in combinations(sorted(edges.items()), 2):
        steps, length, gaps = [], 0.0, []
        spots = []
        for line_a, ends_a in sides_a:
            for line_b, ends_b in sides_b:
                shared = line_a.intersection(line_b.buffer(JOINT_MM, cap_style="flat"))
                if shared.geom_type != "LineString" or shared.length <= 3 * JOINT_MM:
                    continue
                length += shared.length
                for spot in (Point(shared.coords[0]), Point(shared.coords[-1])):
                    gaps.append(line_b.distance(spot))
                    steps.append(level(line_a, ends_a, spot) - level(line_b, ends_b, spot))
                    spots.append([round(spot.x, 1), round(spot.y, 1)])
        if not steps:
            continue
        swap = sum(steps) < 0
        ends = sorted((-s if swap else s, spot) for s, spot in zip(steps, spots, strict=True))
        joints.append({"upper": name_b if swap else name_a, "lower": name_a if swap else name_b,
                       "length_m": round(length / 1000, 3), "gap_mm": round(max(gaps), 1),
                       "step_mm": [round(ends[0][0], 1), round(ends[-1][0], 1)],
                       "low_end_mm": ends[0][1], "high_end_mm": ends[-1][1]})
    return joints


def roof_supports(spec: Row) -> Row | None:
    """Read both roof families of one Run. Runs without frozen framing or column rows return None."""
    from app.services.calculators import hip_roof_frame

    geometry = spec.get("architecture_geometry") or {}
    ancillary = geometry.get("ancillary_geometry") or {}
    columns_v2 = ancillary.get("columns_v2") or []
    if (spec.get("roof_review_version") != 1 or not ancillary.get("beams_v2") or not columns_v2
            or any("column_label" not in c or "z_bottom_m" not in c for c in columns_v2)):
        return None
    ties, columns, structure = roof_tie_beams(geometry), top_columns(geometry), ancillary.get(STRUCTURE)
    planes = []
    for plane in ancillary.get("roof_planes") or []:
        design = (hip_roof_frame.read(spec) if spec.get("hip_roof_framing")
                  else (plane.get("properties") or {}).get("draft_design"))
        if design:
            planes.append(plane_supports(plane, design, ties, columns, structure))
    if not planes:
        return None
    joints = roof_joints(ancillary["roof_planes"])
    return {"ties": ties, "columns": columns, "ring": _ring(ties, columns), "planes": planes, "joints": joints,
            "sections": roof_sections(geometry, planes, ties, joints),
            "openings": openings_under_ring(geometry, ties), "structure": structure,
            "grids": ancillary.get("structural_grids_v2") or []}
