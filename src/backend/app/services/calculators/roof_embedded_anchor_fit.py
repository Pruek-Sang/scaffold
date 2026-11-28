"""Narrow preliminary cast-in head geometry, never an anchorage resistance.

Four headed studs on a centred rectangular grid, four longitudinal
corner bars in a rectangular rounded closed-tie cage. All tolerances are
explicit upper bounds per coordinate; no statistical cancellation.
Conservatively apply declared minimum axis spacing/edge over the entire
stud path, and envelope the whole path by the maximum head diameter.
No credit for unknown actual construction, reinforcement strength,
supplementary anchor reinforcement, compaction or concrete capacity.
"""
from __future__ import annotations

import math
from copy import deepcopy
from typing import Any, NoReturn, Sequence


def _fail(message: str) -> NoReturn:
    raise ValueError("ROOF_EMBEDDED_ANCHOR: " + message)


def _number(value: Any, name: str, *, zero: bool = False) -> float:
    if type(value) not in (float, int):
        _fail(name + ": finite numeric source required")
    try:
        result = float(value)
    except OverflowError:
        _fail(name + ": finite numeric source required")
    if not math.isfinite(result) or result < 0. or (not zero and result == 0.):
        _fail(name + ": invalid dimension")
    return result


def _vector(value: Any, length: int, name: str, *, signed: bool = False) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) != length:
        _fail(name + ": explicit dimensions required")
    if signed:
        out = []
        for v in value:
            if type(v) not in (int, float):
                _fail(name + ": finite coordinate required")
            try:
                n = float(v)
            except OverflowError:
                _fail(name + ": finite coordinate required")
            if not math.isfinite(n):
                _fail(name + ": finite coordinate required")
            out.append(n)
        return out
    return [_number(v, name) for v in value]


def _fields(row: Any, keys: set[str], name: str) -> dict[str, Any]:
    if not isinstance(row, dict) or set(row) != keys:
        _fail(name + ": exact explicit source fields required")
    return row


def _reference(value: Any, name: str) -> None:
    if (not isinstance(value, str) or not value or value != value.strip()
            or len(value.encode()) > 512 or any(ord(c) < 32 for c in value)):
        _fail(name + ": explicit source reference required")


def _rectangle_distance_inside(x: float, y: float, hx: float, hy: float, radius: float) -> float:
    """Signed distance to the inside of a rounded-rectangle centreline."""
    qx, qy = abs(x) - (hx-radius), abs(y) - (hy-radius)
    return radius - math.hypot(max(qx, 0.), max(qy, 0.)) - min(max(qx, qy), 0.)


def assess_embedded_anchor_fit(
    declaration: dict[str, Any],
    *,
    column_mm: Sequence[float],
    plate_mm: Sequence[float],
    plate_offset_mm: Sequence[float] = (0., 0.),
) -> dict[str, Any]:
    """Recompute conservative clearances in the actual support's coordinates."""
    source = _fields(declaration, {
        "schema", "detail_ref", "basis_ref", "stud_diameter_mm", "head_diameter_mm",
        "stud_grid_mm", "total_depth_mm", "min_axis_edge_mm", "min_axis_spacing_mm",
        "tolerances_mm", "cage", "minimum_metal_clearance_mm",
    }, "declaration")
    if source["schema"] != "scaffold.roof_embedded_anchor_fit/1":
        _fail("unsupported source schema")
    for key in ("detail_ref", "basis_ref"):
        _reference(source[key], key)
    cw, cd, ch = _vector(column_mm, 3, "column_mm")
    pw, pd, pt = _vector(plate_mm, 3, "plate_mm")
    ox, oy = _vector(plate_offset_mm, 2, "plate_offset_mm", signed=True)
    gx, gy = _vector(source["stud_grid_mm"], 2, "stud_grid_mm")
    diameter = _number(source["stud_diameter_mm"], "stud_diameter_mm")
    head = _number(source["head_diameter_mm"], "head_diameter_mm")
    height = _number(source["total_depth_mm"], "total_depth_mm")
    edge = _number(source["min_axis_edge_mm"], "min_axis_edge_mm")
    spacing = _number(source["min_axis_spacing_mm"], "min_axis_spacing_mm")
    gap = _number(source["minimum_metal_clearance_mm"], "minimum_metal_clearance_mm")
    if head <= diameter or height <= pt:
        _fail("headed stud must extend below the plate with a larger head")
    t = _fields(source["tolerances_mm"], {
        "plate_dimension", "stud_location", "stud_straightness", "total_depth",
        "plate_placement", "cage_placement",
    }, "tolerances_mm")
    tol = {key: _number(value, key, zero=True) for key, value in t.items()}
    cage = _fields(source["cage"], {
        "nominal_cover_mm", "required_cover_mm", "longitudinal_diameter_mm",
        "tie_diameter_mm", "tie_mandrel_diameter_mm", "bar_top_depth_mm", "bar_bottom_depth_mm",
        "tie_first_depth_mm", "tie_spacing_mm", "tie_count", "concrete_basis_ref", "reinforcement_basis_ref",
    }, "cage")
    for key in ("concrete_basis_ref", "reinforcement_basis_ref"):
        _reference(cage[key], key)
    c = {key: _number(value, key) for key, value in cage.items() if not key.endswith("_ref")}
    cr = c["longitudinal_diameter_mm"]/2
    tr = c["tie_diameter_mm"]/2
    if type(cage["tie_count"]) is not int or not 1 <= cage["tie_count"] <= 1024:
        _fail("bounded explicit tie count required")
    last_tie = c["tie_first_depth_mm"]+(cage["tie_count"]-1)*c["tie_spacing_mm"]
    if (c["bar_top_depth_mm"] >= c["bar_bottom_depth_mm"] or c["bar_bottom_depth_mm"] > ch
            or c["tie_first_depth_mm"]-tr < c["bar_top_depth_mm"]
            or last_tie+tr > c["bar_bottom_depth_mm"]):
        _fail("actual cage extents and tie locations required")
    # Cage is a rigid, explicitly proposed corner-bar/tie geometry.
    # Tie centreline radius follows the declared internal mandrel radius.
    inner_radius = c["tie_mandrel_diameter_mm"]/2
    radius = inner_radius + tr
    hx = cw/2-c["nominal_cover_mm"]-tr
    hy = cd/2-c["nominal_cover_mm"]-tr
    if min(hx, hy) <= radius or inner_radius <= cr:
        _fail("rounded tie/corner-bar arrangement cannot fit")
    bx = hx-radius+(inner_radius-cr)/math.sqrt(2)
    by = hy-radius+(inner_radius-cr)/math.sqrt(2)
    if min(bx, by) <= cr:
        _fail("corner bars overlap")
    bars = [(sx*bx, sy*by) for sx in (-1., 1.) for sy in (-1., 1.)]
    studs = [(ox+sx*gx/2, oy+sy*gy/2) for sx in (-1., 1.) for sy in (-1., 1.)]

    # Common plate translation cancels in pairwise spacing, not edge
    # distance; independent weld-location and straightness offsets do not.
    stud_path = tol["stud_location"]+tol["stud_straightness"]
    world_path = stud_path+tol["plate_placement"]
    relative_path = world_path+tol["cage_placement"]
    axis_edge = min(cw/2-abs(ox)-gx/2, cd/2-abs(oy)-gy/2)-world_path
    axis_spacing = min(gx,gy)-2*stud_path
    head_cover = min(axis_edge-head/2, ch-height-tol["total_depth"])
    bar_gap = min(math.hypot(max(abs(x-u)-relative_path, 0.), max(abs(y-v)-relative_path, 0.))
                  - head/2-cr for x,y in studs for u,v in bars)
    # The signed rounded-box distance is monotone in absolute x/y.
    # Worst point of each displacement rectangle is its farthest corner.
    tie_gap = min(_rectangle_distance_inside(abs(x)+relative_path, abs(y)+relative_path,
                                             hx, hy, radius)-tr-head/2 for x,y in studs)
    cage_cover = min(c["nominal_cover_mm"], c["bar_top_depth_mm"],
                     c["tie_first_depth_mm"]-tr, ch-c["bar_bottom_depth_mm"],
                     ch-last_tie-tr)-tol["cage_placement"]
    plate_edge = min(cw/2-abs(ox)-pw/2, cd/2-abs(oy)-pd/2) - (
        tol["plate_dimension"]/2+tol["plate_placement"])
    root_land = min(pw/2-gx/2, pd/2-gy/2)-tol["plate_dimension"]/2-tol["stud_location"]-diameter/2
    # All cage steel starts below the plate; conservative even if a
    # corner bar is outside the smaller plate's projection.
    top_gap = min(c["bar_top_depth_mm"], c["tie_first_depth_mm"]-tr)-tol["cage_placement"]-pt
    values = {
        "axis_edge": (axis_edge, edge), "axis_spacing": (axis_spacing, spacing),
        "head_cover": (head_cover, c["required_cover_mm"]),
        "head_to_head_clearance": (axis_spacing-head, gap),
        "longitudinal_bar_clearance": (bar_gap, gap),
        "tie_clearance": (tie_gap, gap),
        "cage_cover": (cage_cover, c["required_cover_mm"]),
        "plate_edge": (plate_edge, 0.), "stud_root_land": (root_land, gap),
        "plate_to_cage_clearance": (top_gap, gap),
        "stud_length_below_plate": (height-tol["total_depth"]-pt, gap),
        "bar_extent_below_stud": (c["bar_bottom_depth_mm"]-tol["cage_placement"]-height-tol["total_depth"], gap),
        "tie_extent_below_stud": (last_tie-tol["cage_placement"]-height-tol["total_depth"], 0.),
    }
    if not all(math.isfinite(v) and math.isfinite(limit) for v,limit in values.values()):
        _fail("nonfinite clearance")
    failures = [key for key,(value,limit) in values.items() if value < limit]
    return {
        "schema": "scaffold.roof_embedded_anchor_fit_report/1",
        "scope": "conservative_declared_geometry_only_not_anchorage_or_rebar_design",
        "status": "geometry_shortfall" if failures else "within_declared_geometry_bounds",
        "detail_ref": source["detail_ref"], "basis_ref": source["basis_ref"],
        "column_mm": [cw,cd,ch], "plate_mm": [pw,pd,pt], "plate_offset_mm": [ox,oy],
        "studs": [{"xy_mm": [x,y], "shaft_diameter_mm": diameter, "head_diameter_mm": head,
                   "nominal_depth_mm": height} for x,y in studs],
        "longitudinal_bars": [{"xy_mm": [x,y], "diameter_mm": 2*cr,
                               "top_depth_mm": c["bar_top_depth_mm"],
                               "bottom_depth_mm": c["bar_bottom_depth_mm"]} for x,y in bars],
        "tie_geometry_mm": {"centreline_half_spans": [hx,hy], "centreline_radius": radius,
                            "diameter": 2*tr, "first_depth": c["tie_first_depth_mm"],
                            "spacing": c["tie_spacing_mm"], "count": cage["tie_count"],
                            "last_depth": last_tie},
        "minimum_axis_edge_mm": axis_edge, "minimum_axis_spacing_mm": axis_spacing,
        "minimum_head_cover_mm": head_cover, "minimum_longitudinal_bar_clearance_mm": bar_gap,
        "minimum_tie_clearance_mm": tie_gap, "minimum_cage_cover_mm": cage_cover,
        "checks": {key: {"lower_bound_mm": value, "required_mm": limit, "passes": value>=limit}
                   for key,(value,limit) in values.items()},
        "failed_checks": failures, "capacity_approval": False,
        "qualification_required": ["actual product and tolerances", "concrete and reinforcement design",
                                   "anchor and plate resistance", "concrete compaction",
                                   "support stiffness and construction inspection"],
    }


def propose_narrow_anchor_layout(
    declaration: dict[str, Any],
    *,
    column_mm: Sequence[float],
    plate_mm: Sequence[float],
    grid_candidates_mm: list[float],
) -> dict[str, Any]:
    """Evaluate all declared candidates deterministically; never relax limits."""
    if not isinstance(grid_candidates_mm, list) or not 1 <= len(grid_candidates_mm) <= 64:
        _fail("one to 64 explicit candidate grids required")
    grids = [_number(v, "grid candidate") for v in grid_candidates_mm]
    if len(set(grids)) != len(grids):
        _fail("duplicate candidate grid")
    selected = None
    checks = []
    for grid in grids:
        candidate = deepcopy(declaration)
        candidate["stud_grid_mm"] = [grid,grid]
        report = assess_embedded_anchor_fit(candidate, column_mm=column_mm, plate_mm=plate_mm)
        checks.append(report)
        if selected is None and report["status"] == "within_declared_geometry_bounds":
            selected = candidate
    return {"schema": "scaffold.roof_embedded_anchor_fit_search/1",
            "status": "candidate_geometry_found" if selected is not None else "no_compatible_geometry",
            "evaluated_count": len(checks), "selected": selected, "checks": checks,
            "capacity_approval": False}
