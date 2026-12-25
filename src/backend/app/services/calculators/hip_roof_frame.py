"""Six-face HIP set-out and member screening on the frozen roof. No inferred FEM or anchors."""

from __future__ import annotations

from copy import deepcopy
import json
import math
from typing import Any

from shapely.geometry import LineString, Point, Polygon

from app.services.calculators.hip_load_transfer import hip_load_transfer
from app.services.calculators.roof_draft_design import (
    BASIS, REVIEW, RoofTransferError, _check, _digest, design_basis, roof_wind, structure_layout,
)
from app.services.calculators.civil_v2.cz_purlin_dsm import PURLIN_CATALOG
from app.services.calculators.roof_draft_drainage import HIP_RULE
from app.services.calculators.roof_design_first import residential_gravity_defaults
from app.services.calculators.roof_site_wind import RoofWind

RULE = "hip_six_faces_framing/1"
PURLIN = "C100x50x20x2.3"
RAFTER = "C150x50x20x3.2"
MAX_PITCH = 900.0
KEY = "hip_roof_framing"
WIND_KEY = "hip_frame_site_wind"
Point3 = tuple[float, float, float]


def _build(roof: dict[str, Any], columns: list[dict[str, Any]], *, before_transfer: bool = False,
           ridge_on_beams: bool = True, site: dict[str, Any] | None = None) -> dict[str, Any]:
    """Rebuild the frame. Runs stored before the load transfer or the middle ridge posts keep their register."""
    solved = roof["properties"]["solved_geometry"]
    wind = roof_wind(site, solved)
    slope = float(solved["inputs"]["slope_deg"])
    cos = math.cos(math.radians(slope))
    if len(solved["faces"]) != 6 or solved["roof_family"] != "hip" or not 0 < slope < 60:
        raise ValueError("HIP framing requires the six frozen pitched faces")
    members: list[dict[str, Any]] = []
    faces = []
    seams: dict[tuple[Point3, Point3], list[str]] = {}
    perimeter = Polygon([p[:2] for p in solved["boundary_mm"]])
    max_span = max_pitch = max_width = 0.
    purlin_drop = (25 + PURLIN_CATALOG[PURLIN].depth_mm / 2) / cos
    frame_drop = (25 + PURLIN_CATALOG[PURLIN].depth_mm + PURLIN_CATALOG[RAFTER].depth_mm / 2) / cos

    def add(role: str, face: str, a: Point3, b: Point3) -> None:
        section = PURLIN if role == "purlin" else RAFTER
        drop = purlin_drop if role == "purlin" else frame_drop
        members.append({"id": f"HF-{len(members)+1:03}", "role": role, "face": face,
                        "section": section, "plies": 2 if role in ("ridge", "hip", "valley") else 1,
                        "length_mm": round(math.dist(a, b), 3),
                        "axis_mm": [[x, y, round(z - drop, 6)] for x, y, z in (a, b)]})

    for face in sorted(solved["faces"], key=lambda f: f["id"]):
        fid = face["id"]
        points: list[Point3] = [(float(x), float(y), float(z)) for x, y, z in face["vertices_mm"]]
        for a, b in zip(points, points[1:] + points[:1]):
            seams.setdefault((min(a, b), max(a, b)), []).append(fid)
        # Mirroring reverses the face vertex order. Locate the actual low edge.
        lows = [p for p in points if math.isclose(p[2], solved["eave_elevation_mm"], abs_tol=.001)]
        dx, dy = (round(v, 9) for v in face["fall_direction_xy"])
        if len(lows) != 2 or sorted((abs(dx), abs(dy))) != [0, 1]:
            raise ValueError("HIP face has no axis-aligned eave")
        ox, oy, oz = min(lows)
        # Face coordinates are along the eave and uphill from it. Include valley extensions.
        polygon = Polygon([(-(x-ox)*dy + (y-oy)*dx, -(x-ox)*dx - (y-oy)*dy) for x, y, z in points])
        u0, v0, u1, v1 = polygon.bounds
        if not polygon.is_valid or abs(v0) > 1e-5 or v1 <= 0:
            raise ValueError("Invalid HIP face projection")
        count = math.ceil((u1 - u0) / MAX_PITCH)
        rows = math.ceil(v1 / (cos * BASIS["sheet_span_mm"]))
        width, pitch = (u1 - u0) / count, v1 / (rows * cos)
        max_width, max_pitch = max(width, max_width), max(pitch, max_pitch)
        faces.append({"face": fid, "pitch_mm": round(pitch, 3), "spacing_mm": round(width, 3)})

        def xyz(u: float, v: float) -> Point3:
            return (ox - dy*u - dx*v, oy + dx*u - dy*v, oz + v * math.tan(math.radians(slope)))

        for role, n in (("rafter", count), ("purlin", rows)):
            # Half bays at the boundary. A perimeter carrier and the shared seams close each face.
            for i in range(n):
                u = u0 + (i + .5) * width
                v = (i + .5) * v1 / rows
                axis = LineString([(u, v0), (u, v1)] if role == "rafter" else [(u0, v), (u1, v)])
                cut = polygon.intersection(axis)
                for segment in getattr(cut, "geoms", [cut]):
                    if segment.geom_type != "LineString" or segment.length < .001:
                        continue
                    start, end = xyz(*segment.coords[0]), xyz(*segment.coords[-1])
                    add(role, fid, start, end)
                    if role == "rafter":
                        max_span = max(max_span, math.dist(start, end))
    for (a, b), owners in sorted(seams.items()):
        if len(owners) == 1:
            if not perimeter.boundary.buffer(.001).covers(LineString([a[:2], b[:2]])):
                raise ValueError("HIP face edge lacks a neighbour")
            role = "eave"
        elif len(owners) == 2:
            if math.isclose(a[2], b[2]):
                role = "ridge"
            else:
                # The valley starts at the re-entrant eave, never at a convex hip.
                low = min(a, b, key=lambda p: p[2])
                outside_corner = sum(perimeter.contains(Point(low[0]+x, low[1]+y)) for x in (-1, 1) for y in (-1, 1))
                role = "valley" if outside_corner == 3 else "hip"
        else:
            raise ValueError("Non-manifold HIP seam")
        add(role, "/".join(sorted(owners)), a, b)
    if sum(m["role"] == "valley" for m in members) != 1:
        raise ValueError("Expected a single HIP valley")
    # A two-bearing simple-span envelope. The primary carriers themselves require a frame solution.
    gravity = residential_gravity_defaults()
    tight_pitch = min(f["pitch_mm"] for f in faces)
    checks = [
        _check("purlin", PURLIN, 1, max_width, (0., max_width), max_pitch, max_width, slope, gravity=gravity,
               wind=wind.corner() if wind else None),
        _check("rafter", RAFTER, 1, max_span, (0., max_span), max_width, max_pitch, slope,
               extra_kn_m=PURLIN_CATALOG[PURLIN].weight_kg_m * 9.80665e-3 * max_width / tight_pitch,
               gravity=gravity, wind=_rafter_wind(wind, members, max_width, max_span) if wind else None),
    ]
    steel = math.fsum(m["length_mm"] * m["plies"] * PURLIN_CATALOG[m["section"]].weight_kg_m / 1000
                      for m in members)
    # A terrace curb stub stops at the parapet and never reaches the roof.
    grid = sorted([[str(c["id"]), float(c["x_m"]) * 1000, float(c["y_m"]) * 1000]
                   for c in columns if c["floor_number"] == 2
                   and (before_transfer or not (c.get("properties") or {}).get("terrace_curb_stub"))])
    transfer: dict[str, Any] = {}
    if not before_transfer:
        try:
            transfer = {"load_transfer": hip_load_transfer(
                solved, members, grid, gravity, ridge_on_beams=ridge_on_beams, wind=wind)}
        except RoofTransferError as exc:
            # Keep the drawn frame and name the gap. The civil load path then stays NEEDS_EVIDENCE.
            transfer = {"load_transfer": None, "load_transfer_gap": str(exc)}
    carrier_review = ("Primary carriers, restraint, posts and load transfer to upper grid" if before_transfer
                      else "Restraint of the primary carriers and the sized posts, tie beams and seats" if ridge_on_beams
                      else "Primary carrier sections, restraint, node posts and their beams on the upper grid")
    result: dict[str, Any] = {
        "schema": RULE, "roof_id": roof["id"], "geometry_sha256": solved["geometry_sha256"],
        "members": members, "faces": faces, "basis": {**design_basis(wind), "gravity_defaults_kn_m2": gravity},
        "checks": checks,
        "steel_kg": round(steel, 3), "upper_grid_mm": grid, "construction_release": False,
        "review": [carrier_review, *REVIEW], **transfer,
    }
    result["sha256"] = _digest(result)
    return result


def _rafter_wind(wind: RoofWind, members: list[dict[str, Any]], width: float, span: float) -> tuple[float, float]:
    """Uniform pressure on the longest rafter that bends it as much as the worst drawn rafter in its own zones."""
    result = [0.0, 0.0]
    for member in members:
        if member["role"] != "rafter":
            continue
        (x0, y0, _), (x1, y1, _) = member["axis_mm"]
        plan = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, math.ceil(plan / 200))
        side = (-(y1 - y0) / plan, (x1 - x0) / plan)
        cells = [(x0 + (x1 - x0) * (i + .5) / steps + side[0] * width * k, y0 + (y1 - y0) * (i + .5) / steps + side[1] * width * k,
                  plan / steps * width / 4 / 1e6) for i in range(steps) for k in (-.375, -.125, .125, .375)]
        share = (float(member["length_mm"]) / span) ** 2
        result = [max(old, new * share) for old, new in zip(result, wind.mean(cells), strict=True)]
    return round(result[0], 4), round(result[1], 4)


def _layout(frame: dict[str, Any]) -> dict[str, Any]:
    layout = structure_layout(frame["roof_id"], {
        "roof_geometry_sha256": frame["geometry_sha256"], "members": frame["members"], "checksum": frame["sha256"],
    })
    for item in layout["members"]:
        item["evidence_ref"] = f"{RULE}:{frame['sha256']}"
    return layout


def upper_column_ids(geometry: dict[str, Any]) -> list[str]:
    """Return eligible column IDs only. Grid proximity does not establish a bearing."""
    columns = geometry["ancillary_geometry"].get("columns_v2") or []
    bases = {c["stack_id"] for c in columns if c["floor_number"] == 1}
    upper = [c for c in columns if c["floor_number"] == 2
             and not (c.get("properties") or {}).get("terrace_curb_stub")]
    ids = [c["id"] for c in upper]
    if (not ids or len(set(ids)) != len(ids)
            or any(not c["id"] or c["stack_id"] not in bases for c in upper)):
        raise ValueError("HIP framing requires upper columns on real continuous stacks")
    return sorted(ids)


def attach(snapshot: dict[str, Any], site: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Draw and screen the frame. ``site`` is the record of roof_site_wind."""
    anc = snapshot["ancillary_geometry"]
    if snapshot.get("hip_drainage_rule") != HIP_RULE or len(anc["roof_planes"]) != 1:
        return None
    roof, = anc["roof_planes"]
    props = roof["properties"]
    if {"structure_layout", "structure_bearings", "member_calculations", "frame_analysis"} & props.keys():
        return None
    upper_column_ids(snapshot)
    frame = _build(roof, anc["columns_v2"], site=site)
    props["structure_layout"] = _layout(frame)
    snapshot["hip_frame_sha256"] = frame["sha256"]
    if site:
        snapshot[WIND_KEY] = deepcopy(site)
    return frame


def verify(geometry: dict[str, Any]) -> dict[str, Any]:
    anc = geometry["ancillary_geometry"]
    roof, = anc["roof_planes"]
    for variant in ({}, {"ridge_on_beams": False}, {"before_transfer": True}):
        frame = _build(roof, anc.get("columns_v2", []), site=geometry.get(WIND_KEY), **variant)
        if (geometry.get("hip_drainage_rule") == HIP_RULE and geometry.get("hip_frame_sha256") == frame["sha256"]
                and roof["properties"].get("structure_layout") == _layout(frame)):
            return frame
    raise ValueError("HIP framing differs from frozen faces or upper grid")


def read(spec: dict[str, Any]) -> dict[str, Any]:
    frame = verify(spec["architecture_geometry"])
    civil = spec.get("residential_roof_design_inputs") or {}
    if civil.get("gravity_defaults_kn_m2") != frame["basis"]["gravity_defaults_kn_m2"]:
        raise ValueError("HIP frame gravity differs from Civil V2")
    if json.dumps(spec.get(KEY), sort_keys=True) != json.dumps(frame, sort_keys=True):
        raise ValueError("HIP framing register differs from computed members")
    return frame
