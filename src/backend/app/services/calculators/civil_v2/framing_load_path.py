"""Multi-Storey Structural Grid Proposal & Tributary Load Path (Floor 2 -> Beam -> Column -> Footing).

Replaces the legacy 4-corner Floor-1-only equal-gravity placeholder with:
1. Realistic 3.0–5.5 m structural grids snapped to architectural wall axes
   while keeping PARK-01 clear of interior columns and framing around stair_shafts.
2. Continuous Floor 1 + Floor 2 column stacks (C-A1..C-Xn), Floor 1 grade beams,
   and Floor 2 structural beams.
3. Explicit Slab-on-Ground (PARK-01) vs Suspended One-Way / Two-Way tributary
   load transfer with masonry wall deduplication and strict vertical equilibrium audit
   (sum(R_footings) + sum(R_slab_on_ground) == sum(F_applied)).
"""

from __future__ import annotations

import math
import uuid
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from itertools import combinations, pairwise
from typing import Any

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from app.services.house_traits import has_fixed_frame, has_template
from app.services.calculators.civil_v2.profile_v2 import THAI_2566_LIVE_LOADS_KN_M2, resolve_room_occupancy_load
from app.services.calculators.civil_v2.rc_slab_and_beam import design_rc_beam
from app.services.calculators.civil_v2.stair_frame import LIVE_CLASS, design_strips, plan_stair_frames
from app.services.calculators.civil_v2.support_transfer import (
    edge_shares,
    legacy_edge_beam,
    shared_wall_review,
    transfer_legacy_walls,
    transfer_wall_strips,
)

FRAMING_V2_RULE = "SCAFFOLD-CIVIL-V2-MULTI-STOREY-FRAMING/2"
OPENING_GRID_SOURCE = "structure.preliminary_aperture_grid"


def _beam_headroom(
    beam: dict[str, Any], floor_by_num: dict[int, dict[str, Any]], rooms: list[dict[str, Any]],
    room_polys: dict[str, Polygon], policy: dict[str, Any], shafts: Sequence[Polygon] = (),
) -> dict[str, Any] | None:
    """The height wanted under a floor beam, from the rooms of the storey below that its strip crosses."""
    rule = policy.get("beam_headroom")
    below = floor_by_num.get(int(beam["floor_number"]) - 1)
    if not rule or below is None or beam.get("role") == "half landing":
        return None
    line = LineString([(beam["start_x_m"], beam["start_y_m"]), (beam["end_x_m"], beam["end_y_m"])])
    strip = line.buffer(float(policy["default_beam_width_m"]) / 2, cap_style="flat")

    def over_walk(shaft: Polygon) -> bool:
        """A beam on a shaft side hangs beside the flights. Only the stair beam across the first step has full height."""
        x0, y0, x1, y1 = shaft.bounds
        across_flights = beam["axis"] == ("X" if y1 - y0 > x1 - x0 else "Y")
        return shaft.exterior.intersection(line).length > 0.3 and not (across_flights and beam.get("role"))

    by_stair = any(over_walk(shaft) for shaft in shafts)

    def crossed(level: dict[str, Any]) -> list[dict[str, Any]]:
        return [r for r in rooms if r.get("floor_id") == level["id"] and str(r["id"]) in room_polys
                and room_polys[str(r["id"])].intersection(strip).area > 0.01]

    under = [r for r in crossed(below) if r.get("room_type") not in rule["skip_room_types"]]
    if not under:
        return None
    target = max(float(rule["bedroom_target_m" if "bedroom" in str(r.get("room_type")) else "target_m"]) for r in under)
    own = floor_by_num.get(int(beam["floor_number"]))
    drained = sorted(str(r["id"]) for r in (crossed(own) if own else [])
                     if r.get("room_type") in rule.get("narrow_beside_room_types", ())
                     and max(abs(float(beam[f"{end}_y_m"]) - room_polys[str(r["id"])].bounds[3])
                             for end in ("start", "end")) < 0.05)
    return {"target_m": target, "target_status": rule["status"], "room_ids": sorted(str(r["id"]) for r in under),
            "underside_from_m": round(float(beam["top_z_m"]) - float(below.get("level_z_m", 0.0)) - float(rule["lining_m"]), 4),
            "max_width_m": float(beam["width_m"] if drained or by_stair else rule["max_width_m"]),
            "width_step_m": float(rule["width_step_m"]), **({"kept_narrow_for_room_ids": drained} if drained else {}),
            **({"kept_narrow_for_stair": True} if by_stair else {})}


def _clearer_section(
    beam: dict[str, Any], section: dict[str, Any], headroom: dict[str, Any], profile: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """The narrowest designed section that leaves the wanted height, or the shallowest one that was found."""
    top = headroom["underside_from_m"]
    tried = [section]
    steps = round((headroom["max_width_m"] - beam["width_m"]) / headroom["width_step_m"])
    for step in range(1, steps + 1):
        if top - tried[-1]["depth_m"] >= headroom["target_m"] - 1e-9:
            break
        trial = design_rc_beam({**beam, "width_m": round(beam["width_m"] + step * headroom["width_step_m"], 3)}, profile)
        if trial["passed"]:
            tried.append(trial)
    best = min(tried, key=lambda row: (row["depth_m"], row["width_m"]))
    return best, {
        "clear_m": round(top - best["depth_m"], 4), "target_met": top - best["depth_m"] >= headroom["target_m"] - 1e-9,
        "trials": [{"width_m": t["width_m"], "depth_m": t["depth_m"], "clear_m": round(top - t["depth_m"], 4),
                    "flexure_utilization": t["flexure_utilization"], "deflection_mm": t["deflection_mm"]} for t in tried]}


def _room_polygon(room_id: str, boundaries: list[dict[str, Any]]) -> Polygon | None:
    verts = [b for b in boundaries if str(b.get("room_id")) == room_id]
    if len(verts) < 3:
        return None
    verts.sort(key=lambda b: int(b.get("vertex_order", 0)))
    poly = Polygon([(float(b["x_m"]), float(b["y_m"])) for b in verts])
    return poly if poly.is_valid and poly.area > 1e-4 else None


def panel_polygon(panel: dict[str, Any], boundaries: list[dict[str, Any]]) -> Polygon | None:
    """Outline of a slab panel. A stair panel has no room, so it keeps its own corners."""
    if panel.get("vertices_m"):
        return Polygon(panel["vertices_m"])
    return _room_polygon(str(panel["room_id"]), boundaries)


def _subdivide_axis_coords(
    coords: list[float],
    *,
    priority_coords: list[float] | None = None,
    min_span_m: float = 2.5,
    max_span_m: float = 5.5,
    snap_tol_m: float = 0.45,
) -> list[float]:
    """Select clean structural grid lines spanning [min_span_m, max_span_m] snapped to wall axes.

    Prioritizes perimeter edges of protected zones (e.g. PARK-01, stair_shafts) so grid
    columns sit cleanly on their boundary walls rather than cutting through clear bays.
    """
    if len(coords) < 2:
        return sorted(set(round(c, 4) for c in coords))

    lo, hi = min(coords), max(coords)
    candidates = sorted({round(c, 4) for c in coords if lo + 1e-4 < c < hi - 1e-4})
    priorities = sorted({round(c, 4) for c in (priority_coords or []) if lo + 1e-4 < c < hi - 1e-4})

    selected = [round(lo, 4)]
    cur = lo
    while hi - cur > max_span_m + 1e-4:
        remaining = hi - cur
        n_bays = max(2, math.ceil(remaining / max_span_m))
        ideal_next = cur + remaining / n_bays
        tol = max(snap_tol_m, (max_span_m - min_span_m) * 0.65)
        # First prefer protected-zone boundary coordinates (carport / stair walls)
        valid_priority = [
            c for c in priorities
            if c >= cur + min_span_m - 1e-4
            and c <= hi - min_span_m + 1e-4
            and abs(c - ideal_next) <= tol
        ]
        if valid_priority:
            nxt = min(valid_priority, key=lambda c: abs(c - ideal_next))
        else:
            valid_snaps = [
                c for c in candidates
                if c >= cur + min_span_m - 1e-4
                and c <= hi - min_span_m + 1e-4
                and abs(c - ideal_next) <= tol
            ]
            if valid_snaps:
                nxt = min(valid_snaps, key=lambda c: abs(c - ideal_next))
            else:
                nxt = round(ideal_next, 3)
        selected.append(round(nxt, 4))
        cur = nxt

    selected.append(round(hi, 4))
    return sorted(set(selected))


def _point_inside_protected_zone(
    x: float,
    y: float,
    protected_boxes: list[Polygon],
    *,
    edge_tol: float = 0.15,
) -> bool:
    """True only if (x, y) falls strictly inside a protected clear bay (e.g. parking interior or stair shaft).

    Perimeter columns ON the boundary of parking or stair shafts are ALLOWED and desired
    so beams can frame cleanly around the opening without obstructing the clear zone.
    """
    from shapely.geometry import Point

    pt = Point(x, y)
    for zone in protected_boxes:
        shrunk = zone.buffer(-edge_tol)
        if not shrunk.is_empty and shrunk.contains(pt):
            return True
    return False


@dataclass(frozen=True)
class FramingGrid:
    x_axes: list[float]
    y_axes: list[float]
    room_polys: dict[str, Polygon]
    floor_unions: dict[int, Any]
    protected_zones: list[Polygon]
    stair_polys: list[Polygon]
    stair_polys_by_floor: dict[int, list[Polygon]]
    axis_moves: tuple[dict[str, Any], ...] = ()
    unmoved: FramingGrid | None = None  # The same grid before an axis moved to a wall line.

    def supports(self, x_m: float, y_m: float, floor_number: int) -> bool:
        point = Point(x_m, y_m)
        return (
            not _point_inside_protected_zone(x_m, y_m, self.protected_zones)
            and self.floor_unions[min(self.floor_unions)].distance(point) <= 0.25
            and self.floor_unions[floor_number].distance(point) <= 0.25
        )


def _beam_spans(
    grid: FramingGrid, floor: int,
) -> list[tuple[str, tuple[int, int], tuple[int, int]]]:
    """Use identical supported spans for grid selection and load transfer."""
    active = {
        (i, j) for i, x in enumerate(grid.x_axes) for j, y in enumerate(grid.y_axes)
        if grid.supports(x, y, floor)
    }
    rows = [[(i, j) for i in range(len(grid.x_axes)) if (i, j) in active]
            for j in range(len(grid.y_axes))]
    cols = [[(i, j) for j in range(len(grid.y_axes)) if (i, j) in active]
            for i in range(len(grid.x_axes))]
    voids = [p.buffer(-0.08) for p in grid.stair_polys_by_floor.get(floor, ())
             if floor > min(grid.floor_unions)]
    # A moved axis splits a beam. Each part stays, also the one in front of a recess, or its bay loses an edge.
    kept = [] if grid.unmoved is None else [
        LineString([(grid.unmoved.x_axes[i], grid.unmoved.y_axes[j]) for i, j in (a, b)])
        for _, a, b in _beam_spans(grid.unmoved, floor)]
    spans = []
    for axis, lines in (("X", rows), ("Y", cols)):
        for line in lines:
            for a, b in pairwise(line):
                segment = LineString([(grid.x_axes[i], grid.y_axes[j]) for i, j in (a, b)])
                if grid.floor_unions[floor].distance(segment.centroid) > 0.35 and not any(
                        segment.difference(old.buffer(1e-6)).length < 1e-5 for old in kept):
                    continue
                if any(segment.intersects(void) for void in voids if not void.is_empty):
                    continue
                spans.append((axis, a, b))
    return spans


def _recover_offset_storey_grid(base: FramingGrid, policy: dict[str, Any]) -> FramingGrid:
    """Repartition one interior bay pair using only measured room edges.

    On a recessed upper floor the ordinary perimeter grid can have just one
    column line, or skip an intermediate support across a recessed bay.
    Test actual supported lengths, since consecutive grid spacings alone
    cannot detect either case. A target span is not a capacity approval.
    """
    minimum = float(policy["target_min_span_m"])
    maximum = float(policy["target_max_span_m"])

    def fits_storeys(grid: FramingGrid) -> bool:
        for floor in grid.floor_unions:
            spans = _beam_spans(grid, floor)
            if {axis for axis, _, _ in spans} != {"X", "Y"}:
                return False
            for _, (i, j), (k, m) in spans:
                length = math.hypot(grid.x_axes[k] - grid.x_axes[i], grid.y_axes[m] - grid.y_axes[j])
                if length > maximum + 1e-6:
                    return False
        return True

    if len(base.floor_unions) < 2 or fits_storeys(base):
        return base
    ranked: list[tuple[int, float, int, list[float]]] = []
    for offset, values in enumerate((base.x_axes, base.y_axes)):
        edges = sorted({round(poly.bounds[k], 4) for poly in base.room_polys.values()
                        for k in (offset, offset + 2)})
        for i in range(1, len(values) - 1):
            lo, hi = values[i - 1], values[i + 1]
            options = [e for e in edges if lo + minimum - 1e-6 <= e <= hi - minimum + 1e-6]
            for count in (1, 2):
                for interior in combinations(options, count):
                    gaps = [b - a for a, b in pairwise((lo, *interior, hi))]
                    if min(gaps) < minimum - 1e-6 or max(gaps) > maximum + 1e-6:
                        continue
                    new = values[:i] + list(interior) + values[i + 1:]
                    if new != values:
                        ranked.append((count, max(gaps) - min(gaps), offset, new))

    half = float(policy["default_column_section_m"]) / 2
    for _, _, offset, new in sorted(ranked):
        candidate = replace(base, y_axes=new) if offset else replace(base, x_axes=new)
        if not fits_storeys(candidate):
            continue
        # No new column footprint may intrude into a clear parking or stair bay.
        if any(zone.buffer(-half - 1e-6).intersects(box(x - half, y - half, x + half, y + half))
               for x in candidate.x_axes for y in candidate.y_axes
               if (x not in base.x_axes or y not in base.y_axes)
               and candidate.supports(x, y, min(base.floor_unions))
               for zone in base.protected_zones):
            continue
        return candidate
    return base


def _keep_supports_on_walls(
    base: FramingGrid, walls: list[dict[str, Any]], openings: list[dict[str, Any]], policy: dict[str, Any], *,
    reflect: bool = False,
) -> FramingGrid:
    """Move an interior axis to a nearby wall line when its columns would stand in open floor.

    The span rule picks the wall coordinate nearest the ideal bay. That wall can stop before the axis reaches the
    next support, which leaves a free column in a room. Another wall line within the same span limits is used only
    when fewer columns miss a wall. Walls and openings never move.
    """
    half = float(policy["default_column_section_m"]) / 2
    minimum, maximum = float(policy["target_min_span_m"]), float(policy["target_max_span_m"])
    lines = {str(w.get("id") or f"wall-{i}"): LineString([(float(w[f"{e}_x_m"]), float(w[f"{e}_y_m"])) for e in ("start", "end")])
             for i, w in enumerate(walls)}
    if not lines:
        return base
    network = unary_union(list(lines.values()))
    holes = []
    for item in openings:
        line = lines.get(str(item.get("wall_segment_id")))
        if line is not None and item.get("position_along_wall_m") is not None and item.get("opening_type") != "opening":
            first = float(item["position_along_wall_m"])
            holes.append(LineString([line.interpolate(first), line.interpolate(first + float(item["width_m"]))]))

    def points(grid: FramingGrid) -> list[tuple[int, float, float]]:
        return [(fn, x, y) for fn in sorted(grid.floor_unions) for x in grid.x_axes for y in grid.y_axes
                if grid.supports(x, y, fn)]

    def off_wall(grid: FramingGrid) -> int:
        return sum(network.distance(Point(x, y)) > half + 1e-6 for _, x, y in points(grid))

    def longest(grid: FramingGrid) -> tuple[bool, float]:
        """Both directions framed on every floor, and the longest supported beam."""
        spans = {fn: _beam_spans(grid, fn) for fn in grid.floor_unions}
        return all({axis for axis, _, _ in rows} == {"X", "Y"} for rows in spans.values()), max(
            (math.hypot(grid.x_axes[k] - grid.x_axes[i], grid.y_axes[m] - grid.y_axes[j])
             for rows in spans.values() for _, (i, j), (k, m) in rows), default=0.0)

    result = base
    for offset, name in enumerate(("x_axes", "y_axes")):
        for index in range(1, len(getattr(base, name)) - 1):
            values = getattr(result, name)
            missed, now = off_wall(result), values[index]
            if not missed:
                return result
            reach = max(longest(result)[1], maximum)
            edges = sorted({round(poly.bounds[k], 4) for poly in result.room_polys.values() for k in (offset, offset + 2)})
            ranked = []
            for edge in edges:
                spans = edge - values[index - 1], values[index + 1] - edge
                if edge == now or min(spans) < minimum - 1e-6 or max(spans) > maximum + 1e-6:
                    continue
                axes = values[:index] + [edge] + values[index + 1:]
                candidate = replace(result, y_axes=axes) if offset else replace(result, x_axes=axes)
                framed, span = longest(candidate)
                left = off_wall(candidate)
                known = {(x, y) for _, x, y in points(result)}
                bodies = [box(x - half, y - half, x + half, y + half) for _, x, y in points(candidate) if (x, y) not in known]
                if left >= missed or not framed or span > reach + 1e-6 or any(
                        body.intersects(item) for body in bodies for item in holes) or any(
                        zone.buffer(-half - 1e-6).intersects(body) for body in bodies for zone in result.protected_zones):
                    continue
                ranked.append((left, round(abs(edge - now), 4), round(max(spans), 4), -edge if reflect else edge, candidate))
            if ranked:
                left, *_, chosen = min(ranked, key=lambda row: row[:4])
                move = {"axis": name[0].upper(), "from_m": now, "to_m": getattr(chosen, name)[index],
                        "columns_off_wall": [missed, left]}
                result = replace(chosen, axis_moves=(*result.axis_moves, move))
    return result


def opening_clearance_grid_candidates(
    base: FramingGrid, rooms: list[dict[str, Any]], policy: dict[str, Any],
) -> list[FramingGrid]:
    """Keep supports on walls, allowing a stair setback after a door-driven axis change."""
    from app.services.calculators.stair_access import STAIR_APPROACH_MIN_COLUMN_CLEARANCE_MM
    half = float(policy["default_column_section_m"]) / 2
    target_min = float(policy["target_min_span_m"])
    target_max = float(policy["target_max_span_m"])
    walls = [poly.boundary for poly in base.room_polys.values()]
    wall_network = unary_union(walls)
    parking_clear = []
    for room in rooms:
        parking = base.room_polys.get(str(room["id"]))
        if room.get("room_type") in {"parking", "garage"} and parking is not None:
            left, front, right, back = parking.bounds
            parking_clear.append(box(left + half + 1e-6, front - half, right - half - 1e-6, back + half))
    floor_numbers = tuple(sorted(base.floor_unions))

    def support_signature(grid: FramingGrid) -> tuple[bool, ...]:
        return tuple(grid.supports(x, y, fn) for fn in floor_numbers for x in grid.x_axes for y in grid.y_axes)

    base_supports = support_signature(base)

    setback = half + STAIR_APPROACH_MIN_COLUMN_CLEARANCE_MM / 1000

    def valid_move(grid: FramingGrid, moved: list[tuple[float, float]], stair: Polygon | None = None) -> bool:
        if support_signature(grid) != base_supports:
            return False
        return all(
            (wall_network.distance(Point(x, y)) <= half + 1e-6
             or (stair is not None and stair.distance(Point(x, y)) <= setback + 1e-6
                 and wall_network.distance(Point(x, y)) <= setback + 1e-6))
            and not any(zone.intersects(box(x - half, y - half, x + half, y + half)) for zone in parking_clear)
            for x, y in moved if any(grid.supports(x, y, fn) for fn in floor_numbers)
        )

    ranked = []
    for axis, values in (("x_axes", base.x_axes), ("y_axes", base.y_axes)):
        offset = 0 if axis == "x_axes" else 1
        edges = sorted({round(poly.bounds[index], 4) for poly in base.room_polys.values()
                        for index in (offset, offset + 2)})
        for index in range(1, len(values) - 1):
            previous = values[index]
            for edge in edges:
                if edge == previous or not values[index - 1] < edge < values[index + 1]:
                    continue
                adjacent_spans = edge - values[index - 1], values[index + 1] - edge
                if max(adjacent_spans) > target_max + 1e-6 or min(adjacent_spans) <= 2 * half:
                    continue
                revised_axes = values[:index] + [edge] + values[index + 1:]
                candidate = (replace(base, x_axes=revised_axes) if offset == 0
                             else replace(base, y_axes=revised_axes))
                moved = [(edge, y) for y in base.y_axes] if offset == 0 else [(x, edge) for x in base.x_axes]
                if not valid_move(candidate, moved):
                    continue
                shortfall = max(0.0, target_min - min(adjacent_spans))
                ranked.append(((shortfall, abs(edge - previous), offset, index, edge), candidate))
    aligned = [candidate for _, candidate in sorted(ranked, key=lambda row: row[0])]
    # Move the whole line of supports away from an end landing, never into
    # the shaft. Narrow sites may already need the other axis for a door.
    shifted: list[FramingGrid] = []
    direct: list[FramingGrid] = []
    for grid in [base, *aligned]:
        for stair in grid.stair_polys:
            for index, y in enumerate(grid.y_axes[1:-1], 1):
                if abs(y - stair.bounds[1]) < 1e-6:
                    edge = round(y - setback, 4)
                elif abs(y - stair.bounds[3]) < 1e-6:
                    edge = round(y + setback, 4)
                else:
                    continue
                spans = edge - grid.y_axes[index - 1], grid.y_axes[index + 1] - edge
                if min(spans) < target_min - 1e-6 or max(spans) > target_max + 1e-6:
                    continue
                candidate = replace(grid, y_axes=grid.y_axes[:index] + [edge] + grid.y_axes[index + 1:])
                if (valid_move(candidate, [(x, edge) for x in grid.x_axes], stair)
                        and all(_beam_spans(candidate, fn) == _beam_spans(grid, fn) for fn in floor_numbers)):
                    (direct if grid is base else shifted).append(candidate)
    return [*direct, *aligned, *shifted]


def build_framing_grid(
    architecture_geometry: dict[str, Any], framing_policy: dict[str, Any],
) -> FramingGrid:
    """Use the same multi-storey support grid for opening reservations and civil design."""
    floors = architecture_geometry["floors"]
    floor_by_id = {str(floor["id"]): floor for floor in floors}
    floor_by_num = {int(floor["floor_number"]): floor for floor in floors}
    first_floor = floor_by_num[min(floor_by_num)]
    rooms = architecture_geometry.get("rooms") or []
    boundaries = architecture_geometry.get("boundaries") or []
    walls = architecture_geometry.get("walls") or []
    stair_shafts = (architecture_geometry.get("ancillary_geometry") or {}).get("stair_shafts") or []
    # ── 1. Gather room polygons, wall axes, and protected interior zones ──
    wall_xs: list[float] = []
    wall_ys: list[float] = []
    for w in walls:
        x1, y1 = float(w["start_x_m"]), float(w["start_y_m"])
        x2, y2 = float(w["end_x_m"]), float(w["end_y_m"])
        wall_xs.extend([x1, x2])
        wall_ys.extend([y1, y2])

    room_polys: dict[str, Polygon] = {}
    floor_poly_lists: dict[int, list[Polygon]] = defaultdict(list)
    protected_zones: list[Polygon] = []
    protected_xs: list[float] = []
    protected_ys: list[float] = []
    for r in rooms:
        rid = str(r["id"])
        fl_obj = floor_by_id.get(str(r.get("floor_id")), first_floor)
        fl_num_r = int(fl_obj["floor_number"])
        poly = _room_polygon(rid, boundaries)
        if poly is not None:
            room_polys[rid] = poly
            floor_poly_lists[fl_num_r].append(poly)
            minx, miny, maxx, maxy = poly.bounds
            wall_xs.extend([minx, maxx])
            wall_ys.extend([miny, maxy])
            if str(r.get("room_type") or "").lower() == "parking":
                protected_zones.append(poly)
                protected_xs.extend([minx, maxx])
                protected_ys.extend([miny, maxy])

    stair_polys: list[Polygon] = []
    stair_polys_by_floor: dict[int, list[Polygon]] = defaultdict(list)
    for shaft in stair_shafts:
        sx, sy = float(shaft["x_m"]), float(shaft["y_m"])
        sw, sl = float(shaft["width_m"]), float(shaft["length_m"])
        sp = box(sx, sy, sx + sw, sy + sl)
        stair_polys.append(sp)
        protected_zones.append(sp)
        wall_xs.extend([sx, sx + sw])
        wall_ys.extend([sy, sy + sl])
        protected_xs.extend([sx, sx + sw])
        protected_ys.extend([sy, sy + sl])
        b_fl = int(shaft.get("bottom_floor_number", min(floor_by_num)))
        t_fl = int(shaft.get("top_floor_number", max(floor_by_num)))
        for fn in floor_by_num:
            if b_fl <= fn <= t_fl:
                floor_poly_lists[fn].append(sp)
                stair_polys_by_floor[fn].append(sp)

    if not wall_xs or not wall_ys:
        raise ValueError("Framing V2 requires room boundary or wall coordinates.")

    # The greedy selector walks from the low coordinate. Choose bays in
    # template space, then map axes back to world X without reflecting the site.
    pilot = architecture_geometry.get("pilot_layout") or {}
    reflect = has_template(pilot) and pilot.get("mirror_x") is True
    axis_sum = min(wall_xs) + max(wall_xs)
    if reflect:
        wall_xs = [round(axis_sum - x, 4) for x in wall_xs]
        protected_xs = [round(axis_sum - x, 4) for x in protected_xs]
    x_axes = _subdivide_axis_coords(
        wall_xs,
        priority_coords=protected_xs,
        min_span_m=float(framing_policy["target_min_span_m"]),
        max_span_m=float(framing_policy["target_max_span_m"]),
    )
    if reflect:
        x_axes = [round(axis_sum-x,4) for x in reversed(x_axes)]
    y_axes = _subdivide_axis_coords(
        wall_ys,
        priority_coords=protected_ys,
        min_span_m=float(framing_policy["target_min_span_m"]),
        max_span_m=float(framing_policy["target_max_span_m"]),
    )

    # Build per-floor footprint unions (rooms + stairs) to eliminate floating columns/beams (P-02)
    full_bbox = box(min(wall_xs), min(wall_ys), max(wall_xs), max(wall_ys))
    floor_unions: dict[int, Any] = {}
    for fn in floor_by_num:
        polys = floor_poly_lists.get(fn)
        floor_unions[fn] = unary_union(polys) if polys else full_bbox

    result = FramingGrid(x_axes, y_axes, room_polys, floor_unions, protected_zones, stair_polys, stair_polys_by_floor)
    result = _recover_offset_storey_grid(result, framing_policy)
    before = result
    result = _keep_supports_on_walls(
        result, walls, architecture_geometry.get("openings") or [], framing_policy, reflect=reflect)
    # The roof of a saved plan stands on its stored columns. Only a plan placed on the moved axis may use it.
    stored = (architecture_geometry.get("ancillary_geometry") or {}).get("columns") or []
    for move in result.axis_moves:
        places = {round(float(c[f"{str(move['axis']).lower()}_m"]), 4) for c in stored}
        if move["from_m"] in places and move["to_m"] not in places:
            result = before
            break
    if result.axis_moves:
        result = replace(result, unmoved=before)
    coordinated = architecture_geometry.get("opening_framing_coordination")
    if coordinated is not None:
        # A plan saved before the wall rule keeps the grid that its openings were placed for.
        saved = (coordinated.get("base_x_axes_m"), coordinated.get("base_y_axes_m"))
        known = [grid for grid, axes in ((result, (result.x_axes, result.y_axes)), (before, (before.x_axes, before.y_axes)),
                                         (before, (x_axes, y_axes))) if axes == saved]
        if not known:
            raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: opening coordination grid base changed")
        for candidate in opening_clearance_grid_candidates(known[0], rooms, framing_policy):
            if (candidate.x_axes == coordinated.get("x_axes_m")
                    and candidate.y_axes == coordinated.get("y_axes_m")):
                return candidate
        raise ValueError("NEEDS_ENGINEER_RECONFIRMATION: coordinated opening grid no longer matches source walls")
    return result


_TRIBUTARY_WEIGHTS = {"interior": 1.0, "edge": 0.5, "corner": 0.25}
# Roof action of the framing record and its name in the roof member transfer.
_ROOF_ACTIONS = {
    "dead_roof_equip_kn": "dead_kn", "roof_live_kn": "roof_live_kn",
    "wind_down_kn": "wind_down_kn", "wind_uplift_kn": "wind_uplift_kn",
}
MEMBER_ROOF_METHOD = "member_to_carrier_to_support"


def _member_roof_actions(
    supports: list[dict[str, Any]], equipment_dead_kn: float, roles: dict[str, str],
) -> dict[str, dict[str, float]]:
    """Sum the bearing reactions per stack. Equipment without a fixed position keeps the tributary share."""
    result: dict[str, dict[str, float]] = {}
    for support in supports:
        stack = result.setdefault(support["stack_id"], dict.fromkeys(_ROOF_ACTIONS, 0.0))
        for key, case in _ROOF_ACTIONS.items():
            stack[key] += support["actions_kn"][case]
    if equipment_dead_kn:
        total = math.fsum(_TRIBUTARY_WEIGHTS[role] for role in roles.values())
        for sid, role in roles.items():
            stack = result.setdefault(sid, dict.fromkeys(_ROOF_ACTIONS, 0.0))
            stack["dead_roof_equip_kn"] += equipment_dead_kn * _TRIBUTARY_WEIGHTS[role] / total
    return result


def verify_roof_distribution(framing: dict[str, Any]) -> None:
    """Reconcile the roof actions by stack with the member bearings or the provisional allocation."""
    allocation = framing.get("roof_distribution")
    if allocation is None:
        return  # Older runs predate the per-stack register.
    rows = framing["column_reactions"]
    support_ids = set(allocation["stack_ids"])
    roles = {r["stack_id"]: r["position_role"] for r in rows}
    if (not support_ids <= roles.keys() or len(support_ids) != len(allocation["stack_ids"])
            or len(roles) != len(rows)):
        raise ValueError("Civil V2 roof support inventory mismatch")
    applied = allocation["applied_kn"]
    if allocation["method"] == MEMBER_ROOF_METHOD:
        candidates = allocation["candidate_stack_ids"]
        if len(set(candidates)) != len(candidates) or not set(candidates) <= roles.keys():
            raise ValueError("Civil V2 roof support inventory mismatch")
        expected = _member_roof_actions(
            allocation["supports"], allocation["equipment_dead_kn"], {sid: roles[sid] for sid in candidates},
        )
        if expected.keys() != support_ids or allocation["expected_by_stack"].keys() != support_ids:
            raise ValueError("Civil V2 roof support inventory mismatch")
        for sid, actions in allocation["expected_by_stack"].items():
            if any(not math.isclose(actions[key], expected[sid][key], rel_tol=0, abs_tol=1e-6) for key in _ROOF_ACTIONS):
                raise ValueError("Civil V2 roof distribution mismatch with the member bearings")
    else:
        total = math.fsum(_TRIBUTARY_WEIGHTS[roles[sid]] for sid in support_ids)
        expected = {sid: {key: applied[key] * _TRIBUTARY_WEIGHTS[roles[sid]] / total for key in _ROOF_ACTIONS}
                    for sid in support_ids}
    for key in _ROOF_ACTIONS:
        reaction = math.fsum(r["components"][key] for r in rows)
        if not math.isclose(reaction, applied[key], rel_tol=0, abs_tol=1e-6):
            raise ValueError(f"Civil V2 roof total mismatch for {key}")
    for row in rows:
        share = expected.get(row["stack_id"], {})
        parts = row["components"]
        for key in _ROOF_ACTIONS:
            if (not math.isclose(parts[key], share.get(key, 0.0), rel_tol=0, abs_tol=1e-6)
                    or (key != "dead_roof_equip_kn" and parts[key] != row[key])):
                raise ValueError(f"Civil V2 roof distribution mismatch at {row['column_label']} for {key}")
        dead = parts["dead_slab_beam_wall_kn"] + parts["dead_column_self_kn"] + parts["dead_roof_equip_kn"]
        if (abs(dead - row["dead_kn"]) > 1e-6 or row["live_kn"] != parts["live_kn"]
                or abs(row["service_gravity_kn"] - (dead + parts["live_kn"] + parts["roof_live_kn"])) > 1e-6):
            raise ValueError(f"Civil V2 gravity mismatch at {row['column_label']}")


def _top_column_height(geometry: dict[str, Any], floor_id: str) -> float:
    """Match the upper column to the coordinated wall head only for roofs using that datum."""
    heights = []
    for plane in (geometry.get("ancillary_geometry") or {}).get("roof_planes") or []:
        provenance = (plane.get("properties") or {}).get("input_provenance") or {}
        lift = (provenance.get("eave_elevation_mm") or {}).get("ceiling_lift")
        if lift is not None:
            heights.append(float(lift["wall_height_mm"]) / 1000)
    if not heights:
        return 2.8
    walls = [w for w in geometry["walls"] if str(w["floor_id"]) == floor_id]
    if (len(heights) != 1 or not walls or not math.isfinite(heights[0]) or heights[0] <= 0
            or any(not math.isclose(float(w["height_m"]), heights[0], abs_tol=1e-6) for w in walls)):
        raise ValueError(f"Civil V2 inconsistent roof and wall head on floor {floor_id}")
    return heights[0]


def build_multi_storey_framing_and_load_path(
    *,
    architecture_geometry: dict[str, Any],
    profile: dict[str, Any],
    equipment_loads: dict[str, Any],
    roof_total_dead_kn: float = 0.0,
    roof_total_live_kn: float = 0.0,
    roof_wind_down_kn: float = 0.0,
    roof_wind_uplift_kn: float = 0.0,
    prepare_roof: Callable[[list[dict[str, Any]]], dict[str, Any] | None] | None = None,
    roof_supports: Callable[[list[dict[str, Any]]], dict[str, Any]] | None = None,
    column_sections_m: dict[tuple[str, int], tuple[float, float]] | None = None,
    beam_lateral: dict[str, dict[str, Any]] | None = None,
    hook_room: dict[str, tuple[int, bool]] | None = None,
) -> dict[str, Any]:
    """Synthesize realistic multi-storey grid, column stacks, beams, and tributary load path.

    Returns a deterministic structural model dict containing:
    - ``grids``: X and Y grid coordinates & labels
    - ``columns``: Floor 1 & Floor 2 column segments + stack IDs + position role (interior/edge/corner)
    - ``beams``: Floor 1 grade beams & Floor 2 floor beams with clear spans & tributary UDLs
    - ``beam_designs``: Sections selected before column and foundation reactions
    - ``slab_panels``: Per-panel classification (slab_on_ground vs one_way vs two_way) & load transfers
    - ``room_loads``: Thai Reg. 2566 occupancy loads per room with provenance
    - ``column_reactions``: Service & unfactored components (D, L, Lr, W_down, W_uplift) per support stack
    - ``equilibrium``: Strict vertical force balance audit
    """
    floors = sorted(architecture_geometry.get("floors") or [], key=lambda f: int(f["floor_number"]))
    if not floors:
        raise ValueError("Framing V2 requires at least one floor in architecture_geometry.")

    rooms = list(architecture_geometry.get("rooms") or [])
    walls = list(architecture_geometry.get("walls") or [])
    project_id = str(architecture_geometry.get("project_id") or uuid.uuid4())
    spec_id = str(architecture_geometry.get("spec_id") or uuid.uuid4())
    design_run_id = str(architecture_geometry.get("design_run_id") or uuid.uuid4())
    run_uuid = uuid.UUID(design_run_id)

    floor_by_id = {str(f["id"]): f for f in floors}
    floor_by_num = {int(f["floor_number"]): f for f in floors}
    first_floor = floor_by_num[min(floor_by_num)]

    mat = profile["materials"]
    framing_policy = profile["framing_policy"]
    superimposed = profile["superimposed_dead_load_kn_m2"]
    concrete_gamma = float(mat["concrete_unit_weight_kn_m3"])
    masonry_gamma = float(mat["masonry_unit_weight_kn_m3"])
    default_col_b = float(framing_policy["default_column_section_m"])

    def column_side(stack: str, number: int, axis: str) -> float:
        """Designed section of one storey segment along an axis. The policy section is only the starting size."""
        return (column_sections_m or {}).get((stack, number), (default_col_b, default_col_b))[axis == "Y"]

    beam_b = float(framing_policy["default_beam_width_m"])
    parking_mode = str(framing_policy["parking_slab_mode"])

    grid = build_framing_grid(architecture_geometry, framing_policy)
    x_axes, y_axes = grid.x_axes, grid.y_axes
    room_polys, floor_unions = grid.room_polys, grid.floor_unions
    stair_polys = grid.stair_polys
    min_fl_num = min(floor_by_num)

    x_labels = [chr(ord("A") + i) for i in range(len(x_axes))]
    y_labels = [str(i + 1) for i in range(len(y_axes))]

    grids: list[dict[str, Any]] = []
    for lbl, pos in zip(x_labels, x_axes, strict=True):
        grids.append(
            {
                "id": str(uuid.uuid5(run_uuid, f"v2-grid:X:{lbl}")),
                "project_id": project_id,
                "axis_label": lbl,
                "axis_direction": "X",
                "position_m": pos,
                "source_spec_id": spec_id,
                "design_run_id": design_run_id,
                "source": "design_rule",
                "status": "preliminary",
                "properties": {"source_rule": FRAMING_V2_RULE},
            }
        )
    for lbl, pos in zip(y_labels, y_axes, strict=True):
        grids.append(
            {
                "id": str(uuid.uuid5(run_uuid, f"v2-grid:Y:{lbl}")),
                "project_id": project_id,
                "axis_label": lbl,
                "axis_direction": "Y",
                "position_m": pos,
                "source_spec_id": spec_id,
                "design_run_id": design_run_id,
                "source": "design_rule",
                "status": "preliminary",
                "properties": {"source_rule": FRAMING_V2_RULE},
            }
        )

    # ── 2. Build structural column stacks on valid grid intersections ─────
    # Respect floor footprints: never place floating columns outside the Floor 1 footprint (P-02),
    # and never place columns strictly inside PARK-01 or stair_shafts.
    stack_nodes: dict[str, dict[str, Any]] = {}
    grid_node_lookup: dict[tuple[int, int], str] = {}
    for ix, (xlbl, xm) in enumerate(zip(x_labels, x_axes, strict=True)):
        for iy, (ylbl, ym) in enumerate(zip(y_labels, y_axes, strict=True)):
            if not grid.supports(xm, ym, min_fl_num):
                continue
            is_x_edge = ix in (0, len(x_axes) - 1)
            is_y_edge = iy in (0, len(y_axes) - 1)
            if is_x_edge and is_y_edge:
                position_role = "corner"
            elif is_x_edge or is_y_edge:
                position_role = "edge"
            else:
                position_role = "interior"
            stack_label = f"C-{xlbl}{ylbl}"
            stack_id = str(uuid.uuid5(run_uuid, f"v2-stack:{stack_label}"))
            stack_nodes[stack_id] = {
                "stack_id": stack_id,
                "column_label": stack_label,
                "grid_x": xlbl,
                "grid_y": ylbl,
                "ix": ix,
                "iy": iy,
                "x_m": xm,
                "y_m": ym,
                "position_role": position_role,
            }
            grid_node_lookup[(ix, iy)] = stack_id

    # Create per-floor column segments only where that storey actually exists (zero floating columns!)
    hip_open_terrace = has_fixed_frame(architecture_geometry.get("pilot_layout"))
    enclosed_union_by_floor: dict[int, Any] = {}
    if hip_open_terrace:
        for fn in floor_by_num:
            if fn <= min_fl_num:
                continue
            enc_polys = [
                room_polys[str(r["id"])]
                for r in rooms
                if int(floor_by_id.get(str(r.get("floor_id")), first_floor)["floor_number"]) == fn
                and str(r.get("room_type") or "").lower() not in ("terrace", "balcony", "parking")
                and str(r["id"]) in room_polys
            ] + list(grid.stair_polys_by_floor.get(fn) or [])
            if enc_polys:
                enclosed_union_by_floor[fn] = unary_union(enc_polys)

    columns: list[dict[str, Any]] = []
    floor1_col_by_stack: dict[str, dict[str, Any]] = {}
    active_grid_lookup_by_floor: dict[int, dict[tuple[int, int], str]] = {}
    roof_bearing_stacks_by_floor: dict[int, set[str]] = {}
    sorted_floors = sorted(floors, key=lambda f: int(f["floor_number"]))
    for f_idx, fl in enumerate(sorted_floors):
        fl_num = int(fl["floor_number"])
        fl_union = floor_unions[fl_num]
        fl_enclosed = enclosed_union_by_floor.get(fl_num)
        z_bot = float(fl.get("level_z_m", (fl_num - 1) * 3.0))
        if f_idx + 1 < len(sorted_floors):
            z_top = float(sorted_floors[f_idx + 1].get("level_z_m", z_bot + 3.0))
            storey_col_h = max(2.4, z_top - z_bot)
        else:
            storey_col_h = _top_column_height(architecture_geometry, str(fl["id"]))
        roof_bearing_set: set[str] = set()
        active_lookup: dict[tuple[int, int], str] = {}
        for stack_id, node in sorted(stack_nodes.items(), key=lambda kv: kv[1]["column_label"]):
            pt_node = Point(node["x_m"], node["y_m"])
            if fl_num > min_fl_num and fl_union.distance(pt_node) > 0.25:
                continue
            is_terrace_curb_stub = (
                fl_enclosed is not None and fl_enclosed.distance(pt_node) > 0.25
            )
            col_h = 0.20 if is_terrace_curb_stub else storey_col_h
            if not is_terrace_curb_stub:
                roof_bearing_set.add(stack_id)
            active_lookup[(node["ix"], node["iy"])] = stack_id
            col_id = str(uuid.uuid5(run_uuid, f"v2-col:{node['column_label']}:F{fl_num}"))
            col_row = {
                "id": col_id,
                "stack_id": stack_id,
                "project_id": project_id,
                "floor_id": str(fl["id"]),
                "floor_number": fl_num,
                "column_label": node["column_label"] if fl_num == 1 else f"{node['column_label']}-F{fl_num}",
                "x_m": node["x_m"],
                "y_m": node["y_m"],
                "z_bottom_m": round(z_bot, 4),
                "height_m": round(col_h, 4),
                "section_width_m": column_side(stack_id, fl_num, "X"),
                "section_depth_m": column_side(stack_id, fl_num, "Y"),
                "section_type": "rectangular",
                "material": "reinforced_concrete",
                "position_role": node["position_role"],
                "source_spec_id": spec_id,
                "design_run_id": design_run_id,
                "source": "design_rule",
                "status": "preliminary",
                "properties": {
                    "source_rule": FRAMING_V2_RULE,
                    "stack_id": stack_id,
                    "grid_ref": f"{node['grid_x']}-{node['grid_y']}",
                    "position_role": node["position_role"],
                    **({"terrace_curb_stub": True} if is_terrace_curb_stub else {}),
                },
            }
            columns.append(col_row)
            if fl_num == min_fl_num:
                floor1_col_by_stack[stack_id] = col_row
        roof_bearing_stacks_by_floor[fl_num] = roof_bearing_set
        active_grid_lookup_by_floor[fl_num] = active_lookup

    # Freeze the roof against the actual storey IDs before any load is allocated.
    roof_frame = prepare_roof(columns) if prepare_roof is not None else None
    member_roof = roof_supports(columns) if roof_supports is not None else {}
    # The head of a roof column stops where its designed ring beam or steel seat starts.
    heads = member_roof.pop("column_tops_m", {})
    for column in columns:
        if column["id"] in heads:
            column["height_m"] = round(heads[column["id"]] - column["z_bottom_m"], 4)

    # ── 3. Build structural beam lines along X and Y grid axes per floor ──
    # Connects adjacent active columns on each floor, omitting floating beams outside
    # the floor footprint (P-02) and omitting upper-floor beams that cut through a stair
    # opening interior (P-08).
    column_by_storey = {(c["floor_number"], c["stack_id"]): c["id"] for c in columns}
    beams_by_floor: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for fl in sorted_floors:
        fl_num = int(fl["floor_number"])
        fl_id = str(fl["id"])
        fl_z = float(fl.get("level_z_m", (fl_num - 1) * 3.0))
        slab_t = float(fl.get("slab_thickness_m", framing_policy["default_slab_thickness_m"]))
        prefix = "GB" if fl_num == 1 else f"B{fl_num}"
        fl_lookup = active_grid_lookup_by_floor[fl_num]
        for idx, (axis, start, end) in enumerate(_beam_spans(grid, fl_num), start=1):
            s_a, s_b = fl_lookup[start], fl_lookup[end]
            x1, y1 = x_axes[start[0]], y_axes[start[1]]
            x2, y2 = x_axes[end[0]], y_axes[end[1]]
            center_len = math.hypot(x2 - x1, y2 - y1)
            # A floor beam rests on the storey below. A grade beam meets the ground storey.
            bearing_floor = max(min_fl_num, fl_num - 1)
            clear_len = max(0.1, center_len - sum(column_side(sid, bearing_floor, axis) for sid in (s_a, s_b)) / 2)
            beam_code = f"{prefix}-{idx:02d}"
            beam_id = str(uuid.uuid5(run_uuid, f"v2-beam:{beam_code}:{s_a}:{s_b}"))
            beams_by_floor[fl_num].append(
                {
                    "id": beam_id,
                    "beam_code": beam_code,
                    "project_id": project_id,
                    "floor_id": fl_id,
                    "floor_number": fl_num,
                    "axis": axis,
                    "support_stack_ids": [s_a, s_b],
                    # Preserve the reaction stack's base IDs. An upper-storey
                    # segment starts at the beam top and is not its bearing below.
                    "support_column_ids": [floor1_col_by_stack[sid]["id"] for sid in (s_a, s_b)],
                    "storey_column_ids": [column_by_storey[fl_num, sid] for sid in (s_a, s_b)],
                    "start_x_m": x1,
                    "start_y_m": y1,
                    "end_x_m": x2,
                    "end_y_m": y2,
                    "top_z_m": round(fl_z - slab_t, 4) if fl_num == 1 else round(fl_z, 4),
                    "center_length_m": round(center_len, 6),
                    "clear_length_m": round(clear_len, 6),
                    "width_m": beam_b,
                    "depth_m": 0.40,  # Refined by rc_slab_and_beam.py
                    # Exact unrounded total force accumulators (kN) from tributary slabs + walls
                    "tributary_slab_dead_kn": 0.0,
                    "tributary_slab_live_kn": 0.0,
                    "wall_dead_kn": 0.0,
                    "wall_ids": [],
                    "slab_panel_ids": [],
                }
            )

    # ── 3b. Beams, posts and slabs of the stairs ──────────────────────────
    def secondary_beam(
        number: int, code: str, axis: str, station: float, ends: list[float], role: str,
        supports: list[dict[str, Any]], top_m: float | None = None,
    ) -> dict[str, Any]:
        """A beam that rests on other beams, posts or a column between the main grid lines."""
        fl = floor_by_num[number]
        fl_z = float(fl.get("level_z_m", (number - 1) * 3.0))
        slab_t = float(fl.get("slab_thickness_m", framing_policy["default_slab_thickness_m"]))
        prefix = "GB" if number == 1 else f"B{number}"
        beam_code = f"{prefix}-{code}"
        lo, hi = sorted(ends)
        widths = [column_side(str(s["stack_id"]), max(min_fl_num, number - 1), axis) if s["kind"] == "column" else beam_b
                  for s in supports]
        (x1, y1), (x2, y2) = ((lo, station), (hi, station)) if axis == "X" else ((station, lo), (station, hi))
        stacks = [str(s["stack_id"]) if s["kind"] == "column" else None for s in supports]
        return {
            "id": str(uuid.uuid5(run_uuid, f"v2-beam:{beam_code}:{role}")), "beam_code": beam_code,
            "project_id": project_id, "floor_id": str(fl["id"]), "floor_number": number, "axis": axis, "role": role,
            "supports": supports, "support_stack_ids": stacks,
            "support_column_ids": [floor1_col_by_stack[sid]["id"] for sid in stacks if sid],
            "storey_column_ids": [column_by_storey[number, sid] for sid in stacks if sid and (number, sid) in column_by_storey],
            "start_x_m": x1, "start_y_m": y1, "end_x_m": x2, "end_y_m": y2,
            "top_z_m": round(top_m if top_m is not None else fl_z - slab_t if number == 1 else fl_z, 4),
            "center_length_m": round(hi - lo, 6), "clear_length_m": round(max(0.1, hi - lo - sum(widths) / 2), 6),
            "width_m": beam_b, "depth_m": 0.40, "tributary_slab_dead_kn": 0.0, "tributary_slab_live_kn": 0.0,
            "wall_dead_kn": 0.0, "wall_ids": [], "slab_panel_ids": [],
        }

    room_shapes: dict[int, list[Any]] = defaultdict(list)
    for r in rooms:
        if str(r["id"]) in room_polys:
            room_shapes[int(floor_by_id.get(str(r.get("floor_id")), first_floor)["floor_number"])].append(room_polys[str(r["id"])])
    bare = [int(fl["floor_number"]) for fl in sorted_floors if not beams_by_floor.get(int(fl["floor_number"]))]
    if bare:
        raise ValueError(f"NEEDS_ENGINEER_INPUT: floor {bare[0]} has no beam between its columns; review the room layout.")
    stairs = plan_stair_frames(architecture_geometry, beams_by_floor, columns, secondary_beam, room_shapes)
    # A half landing lies between two storeys. It carries no floor panel and no wall.
    floor_beams_of = {number: [b for b in rows if b.get("role") != "half landing"] for number, rows in beams_by_floor.items()}
    stair_rooms: dict[str, dict[str, Any]] = {}
    for stair_plan in stairs:
        for panel in stair_plan["panels"]:
            number = panel["floor_number"]
            rid = f"stair:{stair_plan['shaft_id']}:{panel['room_code']}"
            stair_rooms[rid] = {"id": rid, "floor_id": floor_by_num[number]["id"], "room_code": panel["room_code"],
                                "room_type": LIVE_CLASS, "name": panel["room_code"], "area_sqm": panel["shape"].area, "panel": panel}
            room_polys[rid] = panel["shape"]

    # ── 4. Deduplicated masonry wall loads onto supporting beams ──────────
    projected_transfer = has_template(architecture_geometry.get("pilot_layout"))
    wall_review: dict[str, dict[str, Any]] = {}
    incomplete_panels: list[str] = []
    for fl in sorted_floors:
        fl_num = int(fl["floor_number"])
        fl_walls = [w for w in walls if str(w.get("floor_id")) == str(fl["id"])]
        if not projected_transfer:
            transfer_legacy_walls(fl_walls, floor_beams_of[fl_num], masonry_gamma)
            continue
        panel_ids = {
            str(r["id"]) for r in rooms
            if str(r.get("floor_id")) == str(fl["id"]) and str(r["id"]) in room_polys
        }
        wall_review[str(fl_num)] = transfer_wall_strips(
            fl_walls, floor_beams_of[fl_num], masonry_gamma, panel_ids=panel_ids,
        )

    # ── 5. Room occupancy loads & slab panel tributary load transfer ──────
    room_loads: list[dict[str, Any]] = []
    stair_loads: list[dict[str, Any]] = []
    slab_panels: list[dict[str, Any]] = []
    slab_on_ground_dead_kn = 0.0
    slab_on_ground_live_kn = 0.0
    total_applied_room_dead_kn = 0.0
    total_applied_room_live_kn = 0.0

    # Avoid adding a generic partition allowance on top of the explicit gravity estimate.
    finish_and_mep_dl_kpa = float(superimposed["floor_finish"]) + float(superimposed["ceiling_mep"])
    partition_dl_kpa = float(superimposed["partition_allowance"])

    for r in [*rooms, *stair_rooms.values()]:
        rid = str(r["id"])
        fl = floor_by_id.get(str(r.get("floor_id")), first_floor)
        fl_num = int(fl["floor_number"])
        slab_t = float(fl.get("slab_thickness_m", framing_policy["default_slab_thickness_m"]))
        area_m2 = float(r.get("area_sqm", 0.0))
        if area_m2 <= 0 and rid in room_polys:
            area_m2 = float(room_polys[rid].area)

        occ = resolve_room_occupancy_load(
            room_id=rid,
            room_code=str(r.get("room_code") or r.get("name") or rid[:8]),
            room_type=str(r.get("room_type") or ""),
            area_m2=area_m2,
            floor_number=fl_num,
            parking_slab_mode=parking_mode,
        )
        occ["room_name"] = str(r.get("name") or "")
        wall_floor = wall_review.get(str(fl_num))
        if wall_floor is None:
            has_explicit_walls = any(b["wall_ids"] for b in floor_beams_of[fl_num])
        else:
            has_explicit_walls = (wall_floor["applied_kn"] + wall_floor["preliminary_panel_allowance_kn"]) > 0
        sdl_kpa = finish_and_mep_dl_kpa + (0.0 if has_explicit_walls else partition_dl_kpa)
        slab_self_kpa = slab_t * concrete_gamma
        total_dl_kpa = slab_self_kpa + sdl_kpa

        # Deduct upper stair void if any stair shaft intersects this Floor 2 room polygon
        poly = room_polys.get(rid)
        net_area_m2 = area_m2
        if fl_num > 1 and poly is not None and stair_polys and rid not in stair_rooms:
            for sp in stair_polys:
                inter = poly.intersection(sp).area
                if inter > 1e-4:
                    net_area_m2 = max(0.0, net_area_m2 - inter)

        allowance_kn = 0.0
        if wall_floor is not None:
            allowance_kn = wall_floor["pending_support_by_room_kn"].get(rid, 0.0)
            occ["provisional_wall_dead_kn"] = allowance_kn
        if allowance_kn:
            if net_area_m2 <= 1e-8:
                raise ValueError("NEEDS_ENGINEER_INPUT: wall support over an empty slab panel.")
            total_dl_kpa += allowance_kn / net_area_m2
        panel_dead_kn = net_area_m2 * total_dl_kpa
        # Occupancy live load uses statutory room area (or net walkable area after stair void)
        live_area = net_area_m2 if fl_num > 1 else area_m2
        panel_live_kn = live_area * occ["live_load_kn_m2"]
        # Retain gross live_load_exact_kn for geometry replay. Record the force actually applied separately.
        occ["applied_live_area_m2"] = live_area
        occ["applied_live_kn"] = panel_live_kn

        occ["dead_load_kn_m2"] = round(total_dl_kpa, 3)
        occ["dead_load_exact_kn"] = panel_dead_kn
        occ["dead_load_display_kn"] = round(panel_dead_kn, 3)
        occ["net_slab_area_m2"] = round(net_area_m2, 4)
        occ["partition_deduplicated"] = has_explicit_walls
        (stair_loads if rid in stair_rooms else room_loads).append(occ)

        total_applied_room_dead_kn += panel_dead_kn
        total_applied_room_live_kn += panel_live_kn

        # Determine panel dimensions (Lx <= Ly)
        if poly is not None:
            minx, miny, maxx, maxy = poly.bounds
            dx, dy = max(0.5, maxx - minx), max(0.5, maxy - miny)
        else:
            dx = float(r.get("width_m") or math.sqrt(max(area_m2, 1.0)))
            dy = float(r.get("length_m") or max(area_m2, 1.0) / max(dx, 0.5))
        lx, ly = min(dx, dy), max(dx, dy)
        aspect = ly / lx if lx > 0 else 1.0

        panel_id = f"S{fl_num}-{occ['room_code']}"
        if occ["support_path"] == "slab_on_ground":
            slab_on_ground_dead_kn += panel_dead_kn
            slab_on_ground_live_kn += panel_live_kn
            slab_panels.append(
                {
                    "panel_id": panel_id,
                    "room_id": rid,
                    "room_code": occ["room_code"],
                    "floor_number": fl_num,
                    "action_type": "slab_on_ground",
                    "lx_m": round(lx, 3),
                    "ly_m": round(ly, 3),
                    "thickness_m": slab_t,
                    "dead_kn": panel_dead_kn,
                    "live_kn": panel_live_kn,
                    "supporting_beam_ids": [],
                    "load_transfer_note": "Transfers directly to compacted subgrade (ACI 360R); excluded from column footings.",
                }
            )
            continue

        # Suspended slab: One-way (aspect > 2.0) vs Two-way (aspect <= 2.0)
        action_type = "one_way" if aspect > 2.0 else "two_way"
        floor_beams = floor_beams_of[fl_num]
        stair_panel = (stair_rooms.get(rid) or {}).get("panel") or {}
        if poly is not None:
            minx, miny, maxx, maxy = poly.bounds
        else:
            cx, cy = (x_axes[0] + x_axes[-1]) / 2.0, (y_axes[0] + y_axes[-1]) / 2.0
            minx, maxx = cx - dx / 2, cx + dx / 2
            miny, maxy = cy - dy / 2, cy + dy / 2

        # Validate that each axis has real supported members on this storey.
        x_beams = [b for b in floor_beams if b["axis"] == "X"]
        y_beams = [b for b in floor_beams if b["axis"] == "Y"]

        missing_axes = [axis for axis, beams in (("X", x_beams), ("Y", y_beams)) if not beams]
        if missing_axes:
            raise ValueError(
                f"NEEDS_ENGINEER_INPUT: floor {fl_num} lacks supported beams along "
                f"{', '.join(missing_axes)} for suspended slab {panel_id}."
            )

        # Compute exact yield-line tributary shares summing strictly to 1.0
        # For two-way rectangle (Lx <= Ly):
        #   short edges (length Lx): two 45° triangles -> total share = Lx / (2 * Ly)
        #   long edges (length Ly):  two trapezoids    -> total share = 1 - Lx / (2 * Ly)
        if action_type == "one_way":
            long_share = 1.0
            short_share = 0.0
        else:
            short_share = 0.5 * (lx / ly)
            long_share = 1.0 - short_share

        # Identify whether X-beams or Y-beams are the long edges of this room
        x_is_long = dx >= dy
        x_share_each = (long_share if x_is_long else short_share) / 2.0
        y_share_each = (short_share if x_is_long else long_share) / 2.0

        transfers: list[tuple[dict[str, Any], float]] = []
        if stair_panel.get("beams"):
            # The top landing is open beside the flight, so it spans one way between its two beams.
            transfers = [(b, 0.5) for b in floor_beams if b["id"] in stair_panel["beams"]]
            spans_x = transfers[0][0]["axis"] == "Y"
            lx, ly, action_type = (dx, dy, "one_way") if spans_x else (dy, dx, "one_way")
            aspect = ly / lx
            x_share_each = y_share_each = 0.0
        projection_gap = 0.0
        for axis, start, end, edge, weight in (
            ("X", minx, maxx, miny, x_share_each),
            ("X", minx, maxx, maxy, x_share_each),
            ("Y", miny, maxy, minx, y_share_each),
            ("Y", miny, maxy, maxx, y_share_each),
        ):
            if not weight:
                continue
            if not projected_transfer:
                member = legacy_edge_beam(
                    x_beams if axis == "X" else y_beams, axis, start, end,
                    edge if poly is not None else (cy if axis == "X" else cx),
                    has_polygon=poly is not None,
                )
                transfers.append((member, weight))
                continue
            parts, gap = edge_shares(floor_beams, axis, start, end, edge, weight)
            transfers.extend(parts)
            projection_gap += gap
        if poly is None or projection_gap > 1e-8:
            incomplete_panels.append(panel_id)

        # Normalize to guarantee exact 1.0 conservation
        weight_sum = sum(w for _, w in transfers)
        supporting_ids: list[str] = []
        for target_beam, share in transfers:
            frac = share / weight_sum
            target_beam["tributary_slab_dead_kn"] += panel_dead_kn * frac
            target_beam["tributary_slab_live_kn"] += panel_live_kn * frac
            if panel_id not in target_beam["slab_panel_ids"]:
                target_beam["slab_panel_ids"].append(panel_id)
            if target_beam["id"] not in supporting_ids:
                supporting_ids.append(target_beam["id"])

        slab_panels.append(
            {
                "panel_id": panel_id,
                "room_id": rid,
                "room_code": occ["room_code"],
                "floor_number": fl_num,
                "action_type": action_type,
                "lx_m": round(lx, 3),
                "ly_m": round(ly, 3),
                "aspect_ratio": round(aspect, 3),
                "thickness_m": slab_t,
                "dead_kn": panel_dead_kn,
                "live_kn": panel_live_kn,
                "supporting_beam_ids": supporting_ids,
                **({"vertices_m": [[round(x, 4), round(y, 4)] for x, y in list(poly.exterior.coords)[:-1]]}
                   if stair_panel and poly is not None else {}),
            }
        )

    # ── 6. Accumulate exact beam end reactions + column self-weights + roof/equipment ──
    stack_loads: dict[str, dict[str, float]] = {
        sid: {
            "dead_slab_beam_wall_kn": 0.0,
            "dead_column_self_kn": 0.0,
            "dead_roof_equip_kn": 0.0,
            "live_kn": 0.0,
            "roof_live_kn": 0.0,
            "wind_down_kn": 0.0,
            "wind_uplift_kn": 0.0,
        }
        for sid in stack_nodes
    }

    all_beams: list[dict[str, Any]] = []
    beam_designs: list[dict[str, Any]] = []
    total_beam_self_weight_kn = 0.0
    total_wall_on_beams_kn = 0.0

    # Flights and posts load their beams before any beam is sized.
    stair_dead_kn = stair_live_kn = 0.0
    beam_by_id = {b["id"]: b for rows in beams_by_floor.values() for b in rows}

    def rest_on(beam_id: str, origin: str, x: float, y: float, dead: float, live: float) -> None:
        host = beam_by_id[beam_id]
        at = math.hypot(x - host["start_x_m"], y - host["start_y_m"])
        host.setdefault("point_loads", []).append({"from": origin, "at_m": at, "dead_kn": dead, "live_kn": live})

    stair_live = float(THAI_2566_LIVE_LOADS_KN_M2[LIVE_CLASS]["live_load_kn_m2"])
    for stair_plan in stairs:
        stair_plan["designs"] = design_strips(stair_plan, stair_live, float(superimposed["floor_finish"]), profile)
        for strip, design in zip(stair_plan["strips"], stair_plan["designs"], strict=True):
            stair_dead_kn += design["dead_kn"]
            stair_live_kn += design["live_kn"]
            for key, (dead, live) in (("riser_beam_id", design["near_kn"]), ("landing_beam_id", design["far_kn"])):
                host = beam_by_id[strip[key]]
                centre = (strip["centre_m"], host["start_y_m"]) if host["axis"] == "X" else (host["start_x_m"], strip["centre_m"])
                rest_on(strip[key], design["code"], *centre, dead, live)
        for post in stair_plan["posts"]:
            depth = post["z_top_m"] - post["z_bottom_m"]
            weight = post["side_m"] ** 2 * depth * concrete_gamma
            stair_dead_kn += weight
            rest_on(post["host_beam_id"], post["code"], post["x_m"], post["y_m"], weight, 0.0)

    # A beam is sized after every beam that rests on it.
    pending = [b for _, rows in sorted(beams_by_floor.items()) for b in rows]
    waiting = {b["id"]: 0 for b in pending}
    for b in pending:
        for support in b.get("supports") or ():
            if support["kind"] != "column":
                waiting[support["beam_id"]] += 1
    order = []
    while pending:
        ready = [b for b in pending if not waiting[b["id"]]]
        if not ready:
            raise ValueError("NEEDS_ENGINEER_INPUT: stair beams support each other in a loop")
        order.extend(ready)
        pending = [b for b in pending if waiting[b["id"]]]
        for b in ready:
            for support in b.get("supports") or ():
                if support["kind"] != "column":
                    waiting[support["beam_id"]] -= 1

    for b in order:
        # Keep the span estimate only for failed sections. The section search
        # uses wall and slab loads and adds its own candidate self-weight.
        prelim_depth = max(0.35, 0.05 * math.ceil((b["clear_length_m"] / 12.0) / 0.05))
        b["depth_m"] = round(prelim_depth, 3)
        if (beam_lateral or {}).get(b["id"]):
            b["lateral_demand"] = (beam_lateral or {})[b["id"]]
        if (hook_room or {}).get(b["id"]):
            b["hook_room"] = (hook_room or {})[b["id"]]
        section = design_rc_beam(b, profile)
        headroom = _beam_headroom(b, floor_by_num, rooms, room_polys, framing_policy,
                                  grid.stair_polys_by_floor.get(int(b["floor_number"])) or ())
        if headroom and section["passed"]:
            if "hook_room" in b:
                plain = {k: v for k, v in b.items() if k != "hook_room"}
                clear, _ = _clearer_section(plain, design_rc_beam(plain, profile), headroom, profile)
                headroom["hook_depth_max_m"] = clear["depth_m"]
                b["headroom"] = headroom
                section = design_rc_beam(b, profile)
            section, tried = _clearer_section(b, section, headroom, profile)
            headroom.update(tried)
            b["width_m"] = section["width_m"]
            if b["width_m"] > float(framing_policy["default_column_section_m"]) + 1e-9:
                headroom["joint_note"] = "ENGINEER_VERIFY: outer bars pass beside a narrower column"
            b["headroom"] = headroom
        b.pop("lateral_demand", None)  # The design row keeps it. The model holds geometry only.
        b.pop("hook_room", None)
        beam_designs.append(section)
        b["depth_m"] = section["depth_m"]
        b["self_weight_basis"] = "selected_section" if section["passed"] else "span_estimate_unverified"
        self_wt_kn = b["width_m"] * b["depth_m"] * b["clear_length_m"] * concrete_gamma
        b["self_weight_kn"] = self_wt_kn
        total_beam_self_weight_kn += self_wt_kn
        total_wall_on_beams_kn += b["wall_dead_kn"]

        total_b_dead = b["tributary_slab_dead_kn"] + b["wall_dead_kn"] + self_wt_kn
        total_b_live = b["tributary_slab_live_kn"]
        b["total_service_dead_kn"] = total_b_dead
        b["total_service_live_kn"] = total_b_live
        b["service_dead_kn_m"] = total_b_dead / b["clear_length_m"]
        b["service_live_kn_m"] = total_b_live / b["clear_length_m"]

        # Simply supported end reaction = 50% to each end column stack
        b["end_reactions_kn"] = [{"dead": total_b_dead / 2.0, "live": total_b_live / 2.0} for _ in range(2)]
        for point in b.get("point_loads") or ():
            far = min(1.0, max(0.0, point["at_m"] / b["center_length_m"]))
            for end, share in zip(b["end_reactions_kn"], (1.0 - far, far), strict=True):
                end["dead"] += point["dead_kn"] * share
                end["live"] += point["live_kn"] * share
        for index, end in enumerate(b["end_reactions_kn"]):
            sid = b["support_stack_ids"][index]
            if sid:
                stack_loads[sid]["dead_slab_beam_wall_kn"] += end["dead"]
                stack_loads[sid]["live_kn"] += end["live"]
                continue
            name = "start" if index == 0 else "end"
            rest_on(b["supports"][index]["beam_id"], b["beam_code"], b[f"{name}_x_m"], b[f"{name}_y_m"], end["dead"], end["live"])
    # Keep the storey order of the register.
    rank = {b["id"]: n for n, b in enumerate(b for _, rows in sorted(beams_by_floor.items()) for b in rows)}
    all_beams = sorted(order, key=lambda b: rank[b["id"]])
    beam_designs.sort(key=lambda row: rank[row["beam_id"]])

    # Column self-weight per stack across all floors
    total_column_self_weight_kn = 0.0
    for col in columns:
        col_wt_kn = col["section_width_m"] * col["section_depth_m"] * col["height_m"] * concrete_gamma
        col["self_weight_kn"] = col_wt_kn
        stack_loads[col["stack_id"]]["dead_column_self_kn"] += col_wt_kn
        total_column_self_weight_kn += col_wt_kn

    # Distribute roof dead/live/wind & roof-mounted equipment (solar, optional roof tank/HVAC)
    # proportionally by each top-storey roof-bearing column stack's tributary plan weight
    # (never onto Floor-1-only carport columns or uncovered open-terrace curb stubs!).
    roof_stacks = sorted(roof_bearing_stacks_by_floor[max(floor_by_num)])
    total_role_weight = math.fsum(_TRIBUTARY_WEIGHTS[stack_nodes[sid]["position_role"]] for sid in roof_stacks)
    tank_info = equipment_loads["water_tank"]
    tank_to_building_kn = float(tank_info["effective_service_kn"]) if tank_info["transfers_to_building_footings"] else 0.0
    solar_kn = float(equipment_loads["solar"]["service_dead_kn"])
    hvac_building_kn = sum(
        float(u["service_dead_kn"])
        for u in equipment_loads["hvac"]["units"]
        if u["placement"] != "ground_bracket"
    )
    equipment_dead_kn = solar_kn + tank_to_building_kn + hvac_building_kn
    bearings: list[dict[str, Any]] = member_roof.get("supports") or []
    if bearings:
        # The drawn members carry the cover and their own steel. Their totals replace the area totals.
        covered = member_roof["applied_kn"]
        roof_total_dead_kn, roof_total_live_kn = covered["dead_kn"], covered["roof_live_kn"]
        roof_wind_down_kn, roof_wind_uplift_kn = covered["wind_down_kn"], covered["wind_uplift_kn"]
    total_roof_and_equip_dead_kn = roof_total_dead_kn + equipment_dead_kn

    roof_actions = {
        "dead_roof_equip_kn": total_roof_and_equip_dead_kn, "roof_live_kn": roof_total_live_kn,
        "wind_down_kn": roof_wind_down_kn, "wind_uplift_kn": roof_wind_uplift_kn,
    }
    if not roof_stacks and any(roof_actions.values()):
        raise ValueError("No eligible upper column stack for the specified roof actions")
    roof_distribution: dict[str, Any]
    if bearings:
        by_stack = _member_roof_actions(
            bearings, equipment_dead_kn, {sid: stack_nodes[sid]["position_role"] for sid in roof_stacks},
        )
        for sid, actions in by_stack.items():
            stack_loads[sid].update(actions)
        roof_distribution = {
            "method": MEMBER_ROOF_METHOD, "member_reactions": "VERIFIED_PRELIMINARY",
            "candidate_stack_ids": roof_stacks, "stack_ids": sorted(by_stack), "applied_kn": roof_actions,
            "equipment_dead_kn": equipment_dead_kn, "expected_by_stack": by_stack, "supports": bearings,
            "gravity_policy_kn_m2": member_roof["gravity_policy_kn_m2"],
        }
    else:
        for sid in roof_stacks:
            frac = _TRIBUTARY_WEIGHTS[stack_nodes[sid]["position_role"]] / total_role_weight
            for action, value in roof_actions.items():
                stack_loads[sid][action] = value * frac
        roof_distribution = {
            "method": "tributary_role_weights", "member_reactions": "NEEDS_EVIDENCE",
            "stack_ids": roof_stacks, "applied_kn": roof_actions,
            **({"member_reaction_gap": member_roof["gap"]} if member_roof.get("gap") else {}),
        }

    column_reactions: list[dict[str, Any]] = []
    for sid, node in sorted(stack_nodes.items(), key=lambda kv: kv[1]["column_label"]):
        stack_acc = stack_loads[sid]
        total_d = (
            stack_acc["dead_slab_beam_wall_kn"]
            + stack_acc["dead_column_self_kn"]
            + stack_acc["dead_roof_equip_kn"]
        )
        column_reactions.append(
            {
                "stack_id": sid,
                "floor1_column_id": floor1_col_by_stack[sid]["id"],
                "column_label": node["column_label"],
                "grid_ref": f"{node['grid_x']}-{node['grid_y']}",
                "x_m": node["x_m"],
                "y_m": node["y_m"],
                "position_role": node["position_role"],
                "dead_kn": total_d,
                "live_kn": stack_acc["live_kn"],
                "roof_live_kn": stack_acc["roof_live_kn"],
                "wind_down_kn": stack_acc["wind_down_kn"],
                "wind_uplift_kn": stack_acc["wind_uplift_kn"],
                "service_gravity_kn": total_d + stack_acc["live_kn"] + stack_acc["roof_live_kn"],
                "components": stack_acc,
            }
        )

    # ── 7. Strict vertical force equilibrium verification ─────────────────
    sum_footings_dead = sum(r["dead_kn"] for r in column_reactions)
    sum_footings_live = sum(r["live_kn"] for r in column_reactions)
    sum_applied_dead = (
        total_applied_room_dead_kn
        + total_wall_on_beams_kn
        + total_beam_self_weight_kn
        + total_column_self_weight_kn
        + total_roof_and_equip_dead_kn
        + stair_dead_kn
    )
    sum_applied_live = total_applied_room_live_kn + stair_live_kn
    dead_balance_err = abs((sum_footings_dead + slab_on_ground_dead_kn) - sum_applied_dead)
    live_balance_err = abs((sum_footings_live + slab_on_ground_live_kn) - sum_applied_live)
    if dead_balance_err > 1e-6 or live_balance_err > 1e-6:
        raise RuntimeError(
            f"Civil V2 vertical equilibrium violation: dead_err={dead_balance_err:.9f}, live_err={live_balance_err:.9f}"
        )

    result: dict[str, Any] = {
        "rule": FRAMING_V2_RULE,
        "x_axes_m": x_axes,
        "y_axes_m": y_axes,
        **({"axis_moves": list(grid.axis_moves)} if grid.axis_moves else {}),
        "grids": grids,
        "columns": columns,
        "beams": all_beams,
        "beam_designs": beam_designs,
        "slab_panels": slab_panels,
        "room_loads": room_loads,
        "stair_frames": [{**plan, "panels": [{k: v for k, v in p.items() if k != "shape"} for p in plan["panels"]]} for plan in stairs],
        "stair_loads": stair_loads,
        "column_reactions": column_reactions,
        "roof_distribution": roof_distribution,
        "slab_on_ground_totals_kn": {
            "dead_kn": slab_on_ground_dead_kn,
            "live_kn": slab_on_ground_live_kn,
            "service_kn": slab_on_ground_dead_kn + slab_on_ground_live_kn,
        },
        "equilibrium": {
            "applied_dead_kn": sum_applied_dead,
            "footings_dead_kn": sum_footings_dead,
            "slab_on_ground_dead_kn": slab_on_ground_dead_kn,
            "dead_error_kn": dead_balance_err,
            "applied_live_kn": sum_applied_live,
            "footings_live_kn": sum_footings_live,
            "slab_on_ground_live_kn": slab_on_ground_live_kn,
            "live_error_kn": live_balance_err,
            "balanced": True,
        },
    }
    verify_roof_distribution(result)
    if roof_frame is not None:
        result["roof_frame"] = roof_frame
    if projected_transfer:
        result["support_transfer"] = {
            "method": "projected_span_length",
            "wall_basis": "Gross section. Unverified strips shared once by owning panels pending support review.",
            "status": "NEEDS_EVIDENCE" if incomplete_panels or any(
                row["status"] == "NEEDS_EVIDENCE" for row in wall_review.values()
            ) else "PRELIMINARY",
            "walls_by_floor": wall_review,
            "shared_wall_review": shared_wall_review(architecture_geometry, wall_review),
            "incomplete_panel_ids": sorted(incomplete_panels),
            "equilibrium_scope": "Applied loads only. Unassigned wall loads require a support review.",
        }
    return result
