"""Preliminary WCS pipe-axis screening against source geometry, in metres."""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise
from typing import Any

from shapely import STRtree, get_coordinates
from shapely.geometry import LineString, Point, Polygon, box


@dataclass(frozen=True)
class _Prism:
    category: str
    identity: str
    footprint: Polygon
    bottom: float
    top: float

    def __post_init__(self) -> None:
        if (not self.identity or not self.footprint.is_valid or self.footprint.is_empty
                or self.footprint.area <= 0 or not math.isfinite(self.bottom)
                or not math.isfinite(self.top) or self.bottom >= self.top):
            raise ValueError(f"Invalid coordination geometry {self.category}/{self.identity}")


def _beam_footprint(row: dict[str, Any]) -> Polygon:
    """Preserve decimal face coordinates for closed, flat-ended beam spans."""
    (x0, y0), (x1, y1) = row["start_m"], row["end_m"]
    width = row["width_m"]
    if not all(math.isfinite(v) for v in (x0, y0, x1, y1, width)) or width <= 0:
        raise ValueError("Invalid beam dimensions")
    if x0 == x1 and y0 == y1:
        raise ValueError("Missing beam span")
    if x0 != x1 and y0 != y1:
        return LineString([(x0, y0), (x1, y1)]).buffer(width / 2, cap_style="flat")

    # 13.925 - 0.20 / 2 in binary floats can exclude a pipe exactly at 13.825.
    # Use the serialized dimensions, without buffering the pipe or closing real gaps.
    half = Decimal(str(width)) / 2
    if y0 == y1:
        y = Decimal(str(y0))
        return box(min(x0, x1), float(y - half), max(x0, x1), float(y + half))
    x = Decimal(str(x0))
    return box(float(x - half), min(y0, y1), float(x + half), max(y0, y1))


def _structural_prisms(scene: dict[str, Any]) -> list[_Prism]:
    solids = []
    for key in ("beams", "roof_tie_beams"):
        for row in scene.get(key, []):
            footprint = _beam_footprint(row)
            top = row["top_z_m"]
            solids.append(_Prism(key, row["id"], footprint, top - row["depth_m"], top))
    for key in ("slabs", "ceilings"):
        for row in scene.get(key, []):
            footprint = Polygon(row["exterior_m"], row.get("holes_m", []))
            top = row["z_top_m"]
            solids.append(_Prism(key, row["id"], footprint, top - row["thickness_m"], top))
    for key in ("columns", "pedestals", "foundations"):
        for row in scene.get(key, []):
            if key == "foundations":
                x, y = row["center_m"]
                dx, dy = row["width_m"] / 2, row["length_m"] / 2
                top = row["top_z_m"]
                bottom = top - row["depth_m"]
            else:
                x, y = row["x_m"], row["y_m"]
                dx, dy = row["width_m"] / 2, row["depth_m"] / 2
                bottom = row["z_bottom_m"]
                top = bottom + row["height_m"]
            if min(dx, dy) <= 0:
                raise ValueError("Invalid support footprint")
            solids.append(_Prism(key, row["id"], box(x - dx, y - dy, x + dx, y + dy), bottom, top))
    return solids


def _intersection(
    a: tuple[float, float, float], b: tuple[float, float, float], body: _Prism,
) -> tuple[float, float, float] | None:
    """Clip a 3D leg to the Z interval before testing the XY polygon and its holes."""
    dz = b[2] - a[2]
    if dz:
        lo, hi = sorted(((body.bottom - a[2]) / dz, (body.top - a[2]) / dz))
        lo, hi = max(0.0, lo), min(1.0, hi)
        if lo > hi:
            return None
    else:
        if not body.bottom <= a[2] <= body.top:
            return None
        lo, hi = 0.0, 1.0
    start, end = [(a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])) for t in (lo, hi)]
    if start == end:
        if not body.footprint.covers(Point(start)):
            return None
        return start[0], start[1], a[2] + dz * lo
    leg = LineString([start, end])
    overlap = body.footprint.intersection(leg)
    if overlap.is_empty:
        return None
    point = overlap.representative_point()
    t = lo + (hi - lo) * leg.project(point, normalized=True)
    return point.x, point.y, a[2] + dz * t


def _cabinet_relation(
    path: Point | LineString, z0: float | None, z1: float | None, body: _Prism,
) -> str | None:
    """Classify the axis only where it projects onto the equipment footprint."""
    clipped = path.intersection(body.footprint)
    if clipped.is_empty:
        return None
    if z0 is None or z1 is None:
        return "needs_z_over_panel"
    if isinstance(path, Point):
        levels = [z0, z1]
    else:
        levels = [
            z0 + (z1 - z0) * path.project(Point(x, y), normalized=True)
            for x, y in get_coordinates(clipped)
        ]
    if min(levels) > body.top:
        return "axis_above"
    if max(levels) < body.bottom:
        return "axis_below"
    return "axis_intersects"


def screen_pipe_axes(
    scene: dict[str, Any], panel: dict[str, Any] | None = None, *, distances: bool = False,
) -> dict[str, Any]:
    """Report intersections and evidence gaps. DN does not define an outer envelope."""
    sanitary = scene.get("sanitary") or {}
    solids = _structural_prisms(scene)
    review = (panel or {}).get("placement_review") or {}
    work = None
    cabinet = None
    if review.get("cabinet_xy_m"):
        if (not panel or not review.get("source_sha256") or not panel.get("panel_id")
                or review.get("panel_id") != panel["panel_id"] or review.get("floor_id") != panel.get("floor_id")
                or review["floor_id"] not in {s["id"] for s in scene["storeys"]}):
            raise ValueError("Panel clearance source mismatch")
        cabinet = _Prism("cabinet", panel["panel_id"], Polygon(review["cabinet_xy_m"]),
                         review["bottom_z_m"], review["top_z_m"])
        solids.append(cabinet)
        if review.get("working_xy_m"):
            work = Polygon(review["working_xy_m"])
            if not work.is_valid or work.area <= 0:
                raise ValueError("Invalid panel work area")
    identities = {(s.category, s.identity) for s in solids}
    if len(identities) != len(solids):
        raise ValueError("Duplicate coordination solid")
    footprints = STRtree([solid.footprint for solid in solids])
    pending_projections = []
    gaps = []
    cabinet_projections = []
    pending = []
    hard = []
    clearance = []
    complete = 0
    tested_legs = 0
    plan_tests = 0
    other_storey = 0
    legs = 0
    absent_axes = 0
    storeys = {s["id"] for s in scene.get("storeys", [])}
    for pipe in sanitary.get("pipes", []):
        axis = pipe["points"]
        if len(axis) < 2:
            absent_axes += 1
            pending.append({"pipe_id": pipe["id"], "reason": "missing_axis"})
            continue
        if any(len(p) != 3 or p[0] is None or p[1] is None for p in axis):
            raise ValueError("Invalid pipe coordinate")
        missing = [i for i, point in enumerate(axis) if point[2] is None]
        if missing:
            pending.append({"pipe_id": pipe["id"], "reason": "missing_z", "vertices": missing})
        else:
            complete += 1
        if any(type(value) not in (int, float) or not math.isfinite(value)
               for point in axis for value in point if value is not None):
            raise ValueError("Invalid pipe coordinate")
        # Only a single-storey plan projection can be excluded on floor identity.
        # Always test actual WCS heights against the cabinet, including risers.
        elsewhere = (work is not None and pipe.get("floor_id") in storeys
                     and pipe["floor_id"] != review["floor_id"] and not pipe.get("cross_storey"))
        for leg, (a, b) in enumerate(pairwise(axis)):
            legs += 1
            path = Point(a[:2]) if a[:2] == b[:2] else LineString([a[:2], b[:2]])
            if elsewhere:
                other_storey += 1
            elif work is not None:
                plan_tests += 1
                footprint_overlap = work.intersection(path)
                if not footprint_overlap.is_empty:
                    witness = footprint_overlap.representative_point()
                    clearance.append({"pipe_id": pipe["id"], "leg": leg, "panel": review["panel_id"],
                                      "basis": "working_xy_m", "xy_m": [witness.x, witness.y],
                                      "source_sha256": review["source_sha256"]})
            if cabinet is not None:
                relation = _cabinet_relation(path, a[2], b[2], cabinet)
                if relation is not None:
                    cabinet_projections.append({
                        "pipe_id": pipe["id"], "leg": leg, "element_id": cabinet.identity,
                        "relation": relation, "source_sha256": review["source_sha256"],
                    })
            if a[2] is None or b[2] is None:
                # Spatial candidates only. Preserve the missing pair counts and never
                # substitute a storey level or a solid face for the unknown pipe Z.
                vertices = [i for i in (leg, leg + 1) if axis[i][2] is None]
                for index in sorted(footprints.query(path, predicate="intersects")):
                    solid = solids[index]
                    pending_projections.append({
                        "pipe_id": pipe["id"], "leg": leg, "missing_vertices": vertices,
                        "category": solid.category, "element_id": solid.identity,
                        "solid_z_range_m": [solid.bottom, solid.top],
                    })
                continue
            tested_legs += 1
            if distances:
                from .axis_distances import prism_distance

                radius = pipe["dn_mm"] / 2000
                if not math.isfinite(radius) or radius <= 0:
                    raise ValueError("Nominal screening radius must be positive")
                # Anything outside this XY search cannot touch the nominal tube in XYZ.
                near = footprints.query(path, predicate="dwithin", distance=radius + 1e-9)
                for index in sorted(near):
                    body = solids[index]
                    contact = _intersection(a, b, body)
                    gap, on_axis, on_body = prism_distance(a, b, body, contact)
                    gaps.append({
                        "pipe_id": pipe["id"], "leg": leg, "element_id": body.identity,
                        "category": body.category, "xy_overlap": path.intersects(body.footprint),
                        "solid_z_range_m": [body.bottom, body.top],
                        "axis_xyz_m": list(on_axis), "body_xyz_m": list(on_body),
                        "axis_gap_m": gap, "dn_radius_m": radius,
                        "axis_contact": contact is not None, "nominal_alert": gap <= radius + 1e-9,
                    })
            for solid in solids:
                contact = _intersection(a, b, solid)
                if contact is not None:
                    hard.append({"pipe_id": pipe["id"], "leg": leg, "category": solid.category,
                                 "element_id": solid.identity, "xyz_m": list(contact)})
    counts = Counter(p.category for p in solids)
    limits = ["outer_diameters_and_insulation", "conduit_and_tray_xyz", "shaft_and_sleeve_authorization",
              "service_access_heights", "fixture_ports_and_connections"]
    # One pair per leg and known target. When either geometry is absent count
    # one unresolved check per leg/absent axis, never an invented target count.
    coverage = {}
    for key in ("beams", "roof_tie_beams", "slabs", "ceilings", "columns", "pedestals",
                "foundations", "cabinet", *limits):
        tested = tested_legs * counts[key]
        coverage[key] = {"tested": tested, "missing": (legs + absent_axes) * max(1, counts[key]) - tested,
                         "not_applicable": 0}
    coverage["panel_plan"] = {"tested": plan_tests, "missing": legs + absent_axes - plan_tests - other_storey,
                              "not_applicable": other_storey}
    coverage["schematic_risers"] = {"tested": 0, "missing": 0,
                                    "not_applicable": len(sanitary.get("schematic_ids", []))}
    return {
        "scope": "PRELIMINARY / NOT FOR CONSTRUCTION",
        "run_id": scene["lineage"]["design_run_id"],
        "status": "CONFLICT" if hard or clearance else "NEEDS_EVIDENCE",
        "solid_counts": dict(sorted(counts.items())), "pair_coverage": coverage,
        "complete_axes": complete, "unresolved_axes": pending,
        **({"distances": gaps} if distances else {}),
        "pending_z_projections": pending_projections,
        "cabinet_projections": cabinet_projections,
        "xyz_leg_solid_tests": tested_legs * len(solids),
        "schematic_risers": sanitary.get("schematic_ids", []),
        "hard_axis_intersections": hard, "work_area_projections": clearance,
        "panel_work_area": "plan_only" if work is not None else "missing",
        "limits": limits,
    }
