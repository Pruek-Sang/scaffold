"""Pure-Python + NumPy Architectural Dual-Mode 3D Renderer (Zero Blender / Zero External Services).

Renders compiled `scaffold.bim_3d_scene/1` scenes directly into publication-grade PNG bytes in
two deterministic local modes:
  1. `cover_shaded`: Warm architectural shaded colors + directional sun + sky hemisphere fill +
     translucent glazing + soft ground contact shadow + crisp dark silhouette/crease outlines +
     2x supersampled antialiasing (SSAA) — built for A-00 3D Cover & client presentations.
  2. `technical_hidden_line`: Crisp white/light-grey architectural hidden-line rendering with
     sharp black depth/normal crease outlines — built for A-12 3D Cutaway Floor Plans & 3D
     Isometric Stair Diagrams (matching Thai BIM studio sheets).
"""

from __future__ import annotations

import io
import math
from typing import Any, Literal

import numpy as np
from PIL import Image, ImageFilter
from shapely import constrained_delaunay_triangles, get_parts
from shapely.geometry import Polygon, box
from shapely.geometry.polygon import orient

from app.services.bim_lapin.section_cut_mesh import (
    CUT_PALETTE,
    SectionCut,
    cut_faces,
    fill_cut,
)
from app.services.calculators.terrace_deck import GUARD_ABOVE_CURB, guard_bays

RenderMode = Literal["cover_shaded", "technical_hidden_line", "clay_solid"]

# Shaded RGB palette (0..1) aligned with ifc4_writer.py residential warm palette (P3-02)
_PALETTE_SHADED: dict[str, tuple[float, float, float]] = {
    "wall": (0.95, 0.94, 0.90),
    "wall_ext": (0.95, 0.94, 0.90),
    "wall_int": (0.96, 0.95, 0.93),
    "col_plastered": (0.94, 0.93, 0.89),
    "slab_interior": (0.87, 0.84, 0.79),
    "slab_carport": (0.76, 0.77, 0.78),
    "trim_band": (0.78, 0.76, 0.72),
    "parapet_cap": (0.22, 0.25, 0.29),
    "concrete": (0.76, 0.77, 0.78),
    "roof": (0.24, 0.28, 0.34),
    "frame": (0.17, 0.19, 0.23),
    "door_leaf": (0.62, 0.40, 0.22),
    "glass": (0.54, 0.75, 0.90),
    "stair": (0.83, 0.83, 0.82),
    "stair_wood": (0.64, 0.45, 0.28),
    "ceiling": (0.97, 0.97, 0.96),
    "soffit": (0.74, 0.53, 0.33),
    "furn_wood": (0.64, 0.46, 0.30),
    "furn_fabric": (0.52, 0.56, 0.62),
    "furn_bedding": (0.93, 0.91, 0.87),
    "furn_ceramic": (0.96, 0.97, 0.98),
    "furn_counter": (0.79, 0.77, 0.73),
    "site": (0.74, 0.82, 0.67),
}

_PALETTE_TECH: dict[str, tuple[float, float, float]] = {
    "wall": (0.97, 0.97, 0.97),
    "wall_ext": (0.96, 0.96, 0.96),
    "wall_int": (0.98, 0.98, 0.98),
    "col_plastered": (0.92, 0.92, 0.93),
    "slab_interior": (0.93, 0.93, 0.94),
    "slab_carport": (0.88, 0.89, 0.90),
    "trim_band": (0.86, 0.86, 0.87),
    "parapet_cap": (0.72, 0.74, 0.76),
    "concrete": (0.89, 0.90, 0.91),
    "roof": (0.85, 0.86, 0.88),
    "frame": (0.62, 0.64, 0.67),
    "door_leaf": (0.88, 0.88, 0.88),
    "glass": (0.84, 0.91, 0.96),
    "stair": (0.94, 0.94, 0.94),
    "stair_wood": (0.86, 0.84, 0.82),
    "ceiling": (0.98, 0.98, 0.98),
    "soffit": (0.95, 0.95, 0.95),
    "furn_wood": (0.91, 0.91, 0.91),
    "furn_fabric": (0.88, 0.89, 0.90),
    "furn_bedding": (0.96, 0.96, 0.96),
    "furn_ceramic": (0.98, 0.98, 0.98),
    "furn_counter": (0.92, 0.92, 0.92),
    "site": (0.96, 0.97, 0.96),
}


def _triangulate_polygon_2d(pts: list[tuple[float, float]]) -> list[tuple[int, int, int]]:
    """Ear-clipping triangulation for simple (including concave/sawtooth) 2D polygons."""
    n = len(pts)
    if n < 3:
        return []
    # Ensure CCW winding
    area2 = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    idx = list(range(n)) if area2 >= 0 else list(reversed(range(n)))
    tris: list[tuple[int, int, int]] = []

    def _cross2(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    def _pt_in_tri(
        p: tuple[float, float], a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]
    ) -> bool:
        c1 = _cross2(a, b, p)
        c2 = _cross2(b, c, p)
        c3 = _cross2(c, a, p)
        return c1 >= -1e-9 and c2 >= -1e-9 and c3 >= -1e-9

    guard = 0
    while len(idx) > 3 and guard < n * n + 8:
        guard += 1
        clipped = False
        m = len(idx)
        for k in range(m):
            ia, ib, ic = idx[(k - 1) % m], idx[k], idx[(k + 1) % m]
            a, b, c = pts[ia], pts[ib], pts[ic]
            if _cross2(a, b, c) <= 1e-9:
                continue
            if any(_pt_in_tri(pts[j], a, b, c) for j in idx if j not in (ia, ib, ic)):
                continue
            tris.append((ia, ib, ic))
            idx.pop(k)
            clipped = True
            break
        if not clipped:
            break
    if len(idx) == 3:
        tris.append((idx[0], idx[1], idx[2]))
    return tris


def _box_triangles(
    cx: float,
    cy: float,
    z0: float,
    wx: float,
    dy: float,
    hz: float,
    ux: float = 1.0,
    uy: float = 0.0,
) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Return 12 outward-oriented triangles for an oriented 3D box."""
    vx, vy = -uy, ux
    hx, hy = wx / 2.0, dy / 2.0
    z1 = z0 + hz
    corners = [
        np.array([cx + sx * hx * ux + sy * hy * vx, cy + sx * hx * uy + sy * hy * vy, z], dtype=np.float64)
        for z in (z0, z1)
        for sx, sy in ((-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0))
    ]
    faces = (
        (0, 3, 2, 1),  # bottom
        (4, 5, 6, 7),  # top
        (0, 1, 5, 4),  # front (-v)
        (1, 2, 6, 5),  # right (+u)
        (2, 3, 7, 6),  # back (+v)
        (3, 0, 4, 7),  # left (-u)
    )
    out: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
    for a, b, c, d in faces:
        out.append((corners[a], corners[b], corners[c]))
        out.append((corners[a], corners[c], corners[d]))
    return out


def _extruded_poly_z_triangles(
    poly_xy: list[list[float]], z0: float, hz: float
) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    pts = [(float(p[0]), float(p[1])) for p in poly_xy]
    if len(pts) < 3 or hz <= 1e-4:
        return []
    area2 = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    if area2 < 0:
        pts = list(reversed(pts))
    n = len(pts)
    z1 = z0 + hz
    bot = [np.array([x, y, z0], dtype=np.float64) for x, y in pts]
    top = [np.array([x, y, z1], dtype=np.float64) for x, y in pts]
    out: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
    for ia, ib, ic in _triangulate_polygon_2d(pts):
        out.append((top[ia], top[ib], top[ic]))
        out.append((bot[ia], bot[ic], bot[ib]))
    for i in range(n):
        j = (i + 1) % n
        out.append((bot[i], bot[j], top[j]))
        out.append((bot[i], top[j], top[i]))
    return out


def _slab_triangles(
    footprint: Polygon, z0: float, height: float,
) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Triangulate the net bearing surface and expose the sides of every opening."""
    if footprint.is_empty or height <= 1e-4:
        return []
    if not footprint.is_valid:
        raise ValueError("Invalid slab footprint in preview")
    z1 = z0 + height
    dz = np.array([0., 0., height])
    shell = orient(footprint, sign=1.0)
    out: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
    for face in get_parts(constrained_delaunay_triangles(shell)):
        xy = list(orient(face, sign=1.0).exterior.coords)[:-1]
        a, b, c = (np.array([x, y, z1], dtype=np.float64) for x, y in xy)
        out.append((a, b, c))
        out.append((a - dz, c - dz, b - dz))
    # Counterclockwise shell and clockwise holes give outward normals on both.
    for ring in (shell.exterior, *shell.interiors):
        points = list(ring.coords)
        for (x, y), (u, v) in zip(points[:-1], points[1:], strict=True):
            a, b = np.array([x, y, z0]), np.array([u, v, z0])
            c, d = np.array([u, v, z1]), np.array([x, y, z1])
            out.extend(((a, b, c), (a, c, d)))
    return out


def _extruded_profile_sz_triangles(
    profile_sz: list[list[float]],
    origin: tuple[float, float, float],
    run_dir: tuple[float, float],
    width_m: float,
) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Extrude a 2D (s along run, z up) polygon horizontally across `width_m` along `(ruy, -rux, 0)`."""
    pts = [(float(p[0]), float(p[1])) for p in profile_sz]
    if len(pts) < 3 or width_m <= 1e-4:
        return []
    ox, oy, oz = origin
    rux, ruy = run_dir
    ex, ey = ruy, -rux  # +Z_local extrusion vector
    front = [np.array([ox + s * rux, oy + s * ruy, oz + z], dtype=np.float64) for s, z in pts]
    back = [np.array([ox + s * rux + ex * width_m, oy + s * ruy + ey * width_m, oz + z], dtype=np.float64) for s, z in pts]
    out: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
    for ia, ib, ic in _triangulate_polygon_2d(pts):
        out.append((front[ia], front[ic], front[ib]))
        out.append((back[ia], back[ib], back[ic]))
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        out.append((front[i], front[j], back[j]))
        out.append((front[i], back[j], back[i]))
    return out


def _clipped_profile_sz_triangles(
    profile_sz: list[list[float]],
    origin: tuple[float, float, float],
    run_dir: tuple[float, float],
    width: float,
    cut_z: float | None,
    minimum_z: float | None = None,
) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    if len(profile_sz) < 3 or width <= 1e-4:
        return []
    if cut_z is None and minimum_z is None:
        return _extruded_profile_sz_triangles(profile_sz, origin, run_dir, width)

    profile = Polygon(profile_sz)
    s_min, z_min, s_max, z_max = profile.bounds
    local_top = z_max if cut_z is None else min(z_max, cut_z - origin[2])
    local_bottom = z_min if minimum_z is None else max(z_min, minimum_z - origin[2])
    if local_top <= local_bottom:
        return []
    if local_top == z_max and local_bottom == z_min:
        return _extruded_profile_sz_triangles(profile_sz, origin, run_dir, width)

    # Clip the run/elevation profile before extrusion so the cut face is closed.
    triangles = []
    for part in get_parts(profile.intersection(box(s_min, local_bottom, s_max, local_top))):
        if isinstance(part, Polygon) and part.area > 0:
            points = list(orient(part).exterior.coords)[:-1]
            triangles.extend(_extruded_profile_sz_triangles(points, origin, run_dir, width))
    return triangles


def _round_infill(
    op: dict[str, Any], cut_z: float | None,
) -> list[tuple[list[tuple[np.ndarray, np.ndarray, np.ndarray]], str, float]]:
    """A round fixed light, frame and four opaque reveals inside the rough opening."""
    width, height = float(op["width_m"]),float(op["height_m"])
    radius = width/2
    inner = radius - float(op["frame_face_m"])
    if not math.isclose(width,height,abs_tol=1e-6) or not 0 < inner < radius:
        raise ValueError("Invalid circular infill dimensions")
    angle = math.radians(float(op["angle_deg"]))
    ux,uy = math.cos(angle),math.sin(angle)
    cx,cy = op["center_m"][:2]
    cz = float(op["z_bottom_m"])+radius
    pieces = []

    def solid(points: list[list[float]], depth: float, style: str, alpha: float=1.) -> None:
        origin=(cx-uy*depth/2,cy+ux*depth/2,cz)
        tris = _clipped_profile_sz_triangles(points,origin,(ux,uy),depth,cut_z)
        pieces.append((tris,style,alpha))

    # Split on the four square corners and clip in the same local plane as stairs.
    unit = [(math.cos(i*math.pi/32),math.sin(i*math.pi/32)) for i in range(64)]
    rim = [[radius*x,radius*z] for x,z in unit]
    glass = [[inner*x,inner*z] for x,z in unit]
    solid(glass,.015,"glass",.55)
    for i in range(64):
        j=(i+1)%64
        solid([rim[i],rim[j],glass[j],glass[i]],.10,"frame")
    for quadrant in range(4):
        start=quadrant*16
        corner=[math.copysign(radius,v) for v in unit[start+8]]
        arc=[rim[i%64] for i in range(start+16,start-1,-1)]
        solid([corner,*arc],float(op["wall_thickness_m"]),"wall_ext")
    return pieces


def _build_scene_mesh(
    scene: dict[str, Any],
    *,
    mode: RenderMode,
    cut_z_m: float | None = None,
    stair_min_z_m: float | None = None,
    only_stairs: bool = False,
    show_roof: bool = True,
    show_site: bool = True,
    show_furniture: bool = True,
    element_meta_out: dict[int, dict[str, str | None]] | None = None,
) -> tuple[list[tuple[np.ndarray, np.ndarray, np.ndarray, str, float, int]], np.ndarray]:
    """Convert compiled `scaffold.bim_3d_scene/1` into list of `(v0, v1, v2, style_key, alpha, obj_id)`."""
    tris: list[tuple[np.ndarray, np.ndarray, np.ndarray, str, float, int]] = []
    obj_id = 1
    current_meta: dict[str, str | None] = {"id": None, "category": None, "floor_id": None}

    def _set_meta(elem_id: Any, category: str, floor_id: Any = None) -> None:
        current_meta["id"] = str(elem_id) if elem_id is not None and str(elem_id) else None
        current_meta["category"] = category
        current_meta["floor_id"] = str(floor_id) if floor_id is not None and str(floor_id) else None

    def _emit(raw_tris: list[tuple[np.ndarray, np.ndarray, np.ndarray]], style: str, alpha: float = 1.0) -> None:
        nonlocal obj_id
        oid = obj_id
        obj_id += 1
        if element_meta_out is not None and raw_tris:
            element_meta_out[oid] = dict(current_meta)
        for a, b, c in raw_tris:
            tris.append((a, b, c, style, alpha, oid))

    def _clip_z(z0: float, hz: float) -> tuple[float, float] | None:
        if cut_z_m is None:
            return z0, hz
        if z0 >= cut_z_m - 1e-4:
            return None
        return z0, min(hz, cut_z_m - z0)

    def _clip_stair_z(z0: float, hz: float) -> tuple[float, float] | None:
        if stair_min_z_m is not None and z0 < stair_min_z_m:
            hz -= stair_min_z_m - z0
            z0 = stair_min_z_m
            if hz <= 1e-4:
                return None
        return _clip_z(z0, hz)

    storeys = {str(s["id"]): float(s["elevation_m"]) for s in scene.get("storeys") or []}

    # ── Stairs (always included, or isolated when only_stairs=True) ────────
    for st_idx, st in enumerate(scene.get("stairs") or [], start=1):
        _set_meta(st.get("id") or f"stair-{st_idx}", "stair", st.get("floor_id"))
        for flt in st.get("flights") or []:
            waist = flt.get("waist")
            waists = flt.get("waist_segments", [waist] if waist else [])
            for part in waists:
                ox, oy, oz = part["origin_m"]
                rux, ruy = part["run_dir_xy"]
                _emit(
                    _clipped_profile_sz_triangles(
                        part["profile_sz_m"], (float(ox), float(oy), float(oz)),
                        (float(rux), float(ruy)), float(part["width_m"]), cut_z_m, stair_min_z_m,
                    ),
                    "stair",
                )
            if waists:
                for cap in flt.get("tread_caps") or []:
                    cz = _clip_stair_z(float(cap["z_bottom_m"]), float(cap["thickness_m"]))
                    if cz:
                        _emit(_extruded_poly_z_triangles(cap["polygon_m"], cz[0], cz[1]), "stair_wood")
            else:
                for step in flt.get("steps") or []:
                    cz = _clip_stair_z(float(step["z_bottom_m"]), float(step["thickness_m"]))
                    if cz:
                        _emit(_extruded_poly_z_triangles(step["polygon_m"], cz[0], cz[1]), "stair")
        for ld in st.get("landings") or []:
            z0 = float(ld["z_top_m"]) - float(ld["thickness_m"])
            cz = _clip_stair_z(z0, float(ld["thickness_m"]))
            if cz:
                _emit(_extruded_poly_z_triangles(ld["polygon_m"], cz[0], cz[1]), "stair")
        for rl in st.get("railings") or []:
            from app.services.bim_lapin.stair_guard import guard_members

            posts, bars = guard_members(rl)
            for post in posts:
                px, py, pz = post["origin_m"]
                cz = _clip_stair_z(pz, post["height_m"])
                if cz:
                    _emit(_box_triangles(px, py, cz[0], post["width_m"], post["width_m"], cz[1]), "frame")
            for bar in bars:
                _emit(_clipped_profile_sz_triangles(
                    bar["profile_sz_m"], bar["origin_m"], bar["run_dir_xy"], bar["width_m"],
                    cut_z_m, stair_min_z_m,
                ), "frame")

    if only_stairs:
        # Show the portion of the actual floor slab under the entry/exit newels.
        for stair in scene.get("stairs") or []:
            for access in stair.get("access_regions") or []:
                access_polygon = Polygon(access["polygon_m"])
                top_z = float(access["z_top_m"])
                for slab in scene.get("slabs") or []:
                    if not math.isclose(float(slab["z_top_m"]), top_z, abs_tol=0.0001):
                        continue
                    thickness = float(slab["thickness_m"])
                    cz = _clip_z(top_z - thickness, thickness)
                    if cz is None:
                        continue
                    slab_polygon = Polygon(slab["exterior_m"], slab.get("holes_m") or [])
                    for part in get_parts(access_polygon.intersection(slab_polygon)):
                        if isinstance(part, Polygon):
                            _emit(_slab_triangles(part, *cz), "slab_interior")
        all_v = np.array([v for t in tris for v in t[:3]], dtype=np.float64) if tris else np.zeros((1, 3))
        return tris, all_v

    # ── Site Ground Pad ────────────────────────────────────────────────────
    if show_site and cut_z_m is None:
        sp = scene.get("site_pad")
        if isinstance(sp, dict) and len(sp.get("polygon_m") or []) >= 3:
            _emit(
                _extruded_poly_z_triangles(sp["polygon_m"], float(sp["z_top_m"]) - float(sp["thickness_m"]), float(sp["thickness_m"])),
                "site",
            )

    # ── Slabs ──────────────────────────────────────────────────────────────
    for sl_idx, sl in enumerate(scene.get("slabs") or [], start=1):
        _set_meta(sl.get("id") or f"slab-{sl_idx}", "slab", sl.get("floor_id"))
        z0 = float(sl["z_top_m"]) - float(sl["thickness_m"])
        cz = _clip_z(z0, float(sl["thickness_m"]))
        if cz:
            footprint = Polygon(sl["exterior_m"], sl.get("holes_m") or [])
            _emit(_slab_triangles(footprint, *cz), str(sl.get("style_key") or "slab_interior"))

    # ── Walls with Punched Opening Spans (crisp windows & doors!) ─────────
    ops_by_wall: dict[str, list[dict[str, Any]]] = {}
    for op in scene.get("openings") or []:
        host_wid = str(op.get("host_wall_id") or "")
        if host_wid:
            ops_by_wall.setdefault(host_wid, []).append(op)

    for w in scene.get("walls") or []:
        _set_meta(w.get("id"), "wall", w.get("floor_id"))
        st_z = storeys.get(str(w.get("floor_id") or ""), 0.0)
        cz = _clip_z(st_z, float(w["height_m"]))
        if not cz:
            continue
        w_z0, w_h = cz
        sx, sy = float(w["start_m"][0]), float(w["start_m"][1])
        ex, ey = float(w["end_m"][0]), float(w["end_m"][1])
        wlen = float(w["length_m"])
        if wlen < 0.02:
            continue
        ux, uy = (ex - sx) / wlen, (ey - sy) / wlen
        thick = float(w["thickness_m"])
        w_style = "wall_ext" if w.get("is_exterior") else "wall_int"

        w_ops = sorted(ops_by_wall.get(str(w["id"]), []), key=lambda o: float(o.get("position_along_wall_m", 0.0)))
        if not w_ops:
            _emit(_box_triangles((sx + ex) / 2.0, (sy + ey) / 2.0, w_z0, wlen, thick, w_h, ux, uy), w_style)
        else:
            cursor = 0.0
            for op in w_ops:
                t0 = max(cursor, float(op.get("position_along_wall_m", 0.0)))
                t1 = min(wlen, t0 + float(op["width_m"]))
                is_open_terrace_band = (
                    str(op.get("opening_type") or "").lower() == "opening"
                    and op.get("opening_subtype") == "terrace_open_side"
                    and float(op.get("sill_m", 1.1)) <= 0.35
                )
                if t0 - cursor > 0.01:
                    seg_len = t0 - cursor
                    tm = (cursor + t0) / 2.0
                    seg_h = (
                        min(w_h, max(0.05, st_z + float(op.get("sill_m", 0.2)) - w_z0))
                        if is_open_terrace_band and seg_len <= 0.30
                        else w_h
                    )
                    _emit(_box_triangles(sx + ux * tm, sy + uy * tm, w_z0, seg_len, thick, seg_h, ux, uy), w_style)
                if t1 > t0 + 0.01:
                    op_w = t1 - t0
                    tm = (t0 + t1) / 2.0
                    sill_z = st_z + float(op.get("sill_m", 0.0))
                    head_z = sill_z + float(op["height_m"])
                    # Sill wall beneath window
                    if sill_z > w_z0 + 0.01:
                        sh = min(sill_z, w_z0 + w_h) - w_z0
                        if sh > 0.01:
                            _emit(_box_triangles(sx + ux * tm, sy + uy * tm, w_z0, op_w, thick, sh, ux, uy), w_style)
                    # Lintel wall above door/window (skip residual <= 15 mm tolerance strip)
                    if head_z < w_z0 + w_h - 0.015:
                        lh = (w_z0 + w_h) - max(head_z, w_z0)
                        if lh > 0.015:
                            _emit(_box_triangles(sx + ux * tm, sy + uy * tm, max(head_z, w_z0), op_w, thick, lh, ux, uy), w_style)
                cursor = max(cursor, t1)
            if wlen - cursor > 0.01:
                seg_len = wlen - cursor
                tm = (cursor + wlen) / 2.0
                last_op = w_ops[-1]
                last_is_terrace = (
                    str(last_op.get("opening_type") or "").lower() == "opening"
                    and last_op.get("opening_subtype") == "terrace_open_side"
                    and float(last_op.get("sill_m", 1.1)) <= 0.35
                )
                seg_h = (
                    min(w_h, max(0.05, st_z + float(last_op.get("sill_m", 0.2)) - w_z0))
                    if last_is_terrace and seg_len <= 0.30
                    else w_h
                )
                _emit(_box_triangles(sx + ux * tm, sy + uy * tm, w_z0, seg_len, thick, seg_h, ux, uy), w_style)

    # ── Doors & Windows (Anthracite Frame + Mullions + Sill + Translucent Glazing) ──
    for op in scene.get("openings") or []:
        kind = str(op.get("opening_type") or "").lower()
        if kind == "opening":
            if op.get("opening_subtype") == "terrace_open_side" and float(op.get("sill_m", 1.1)) <= 0.35:
                # Tempered glass balustrade + dark aluminum handrail + stanchions atop balcony curb.
                _set_meta(op.get("id"), "opening", op.get("floor_id"))
                guard_h = GUARD_ABOVE_CURB / 1000
                cz_g = _clip_z(float(op["z_bottom_m"]), guard_h)
                if cz_g:
                    gz0, gh = cz_g
                    cx, cy = float(op["center_m"][0]), float(op["center_m"][1])
                    ow = float(op["width_m"])
                    rad = math.radians(float(op.get("angle_deg", 0.0)))
                    ux, uy = math.cos(rad), math.sin(rad)
                    rail_h = 0.045
                    shoe_h = 0.04
                    glass_h = max(0.05, gh - rail_h - shoe_h)
                    _emit(_box_triangles(cx, cy, gz0, ow + 0.16, 0.048, shoe_h, ux, uy), "frame")
                    if gh > rail_h + shoe_h:
                        _emit(_box_triangles(cx, cy, gz0 + shoe_h, ow + 0.12, 0.018, glass_h, ux, uy), "glass", alpha=0.52)
                        _emit(_box_triangles(cx, cy, gz0 + gh - rail_h, ow + 0.20, 0.052, rail_h, ux, uy), "frame")
                    # End & intermediate slim dark stanchion posts (~1.6 m spacing)
                    n_bays = guard_bays(1000 * ow)
                    for i_p in range(n_bays + 1):
                        off = -ow / 2.0 + (ow * i_p / n_bays)
                        _emit(_box_triangles(cx + ux * off, cy + uy * off, gz0, 0.04, 0.04, gh, ux, uy), "frame")
            continue
        _set_meta(op.get("id"), kind or "opening", op.get("floor_id"))
        cz = _clip_z(float(op["z_bottom_m"]), float(op["height_m"]))
        if not cz:
            continue
        oz0, oh = cz
        cx, cy = float(op["center_m"][0]), float(op["center_m"][1])
        ow = float(op["width_m"])
        rad = math.radians(float(op.get("angle_deg", 0.0)))
        ux, uy = math.cos(rad), math.sin(rad)
        f = float(op.get("frame_face_m", 0.045))
        if kind == "window" and op.get("opening_subtype") == "fixed_circular_infill":
            for triangles, style, opacity in _round_infill(op,cut_z_m):
                _emit(triangles,style,opacity)
        elif kind == "window":
            # Frame bars + sill + center mullion
            win_d = 0.115
            _emit(_box_triangles(cx, cy, oz0, ow, win_d, f, ux, uy), "frame")
            if oh > f * 2.0:
                _emit(_box_triangles(cx, cy, oz0 + oh - f, ow, win_d, f, ux, uy), "frame")
            _emit(_box_triangles(cx - ux * (ow / 2.0 - f / 2.0), cy - uy * (ow / 2.0 - f / 2.0), oz0, f, win_d, oh, ux, uy), "frame")
            _emit(_box_triangles(cx + ux * (ow / 2.0 - f / 2.0), cy + uy * (ow / 2.0 - f / 2.0), oz0, f, win_d, oh, ux, uy), "frame")
            if int(op.get("panel_count", 2)) >= 2 and ow > 0.45:
                _emit(_box_triangles(cx, cy, oz0 + f, 0.038, 0.065, max(0.05, oh - 2 * f), ux, uy), "frame")
            # Sill trim
            _emit(_box_triangles(cx, cy, oz0 - 0.025, ow + 0.06, 0.145, 0.032, ux, uy), "soffit")
            # Translucent blue glazing
            _emit(_box_triangles(cx, cy, oz0 + f, max(0.05, ow - 2 * f), 0.015, max(0.05, oh - 2 * f), ux, uy), "glass", alpha=0.58)
        else:
            # Proud door casing (reads cleanly in both PBR and clay modes) + recessed leaf + handle
            door_frame_d = max(0.17, float(op.get("wall_thickness_m", 0.15)) + 0.02)
            _emit(_box_triangles(cx, cy, oz0 + oh - f, ow, door_frame_d, f, ux, uy), "frame")
            _emit(_box_triangles(cx - ux * (ow / 2.0 - f / 2.0), cy - uy * (ow / 2.0 - f / 2.0), oz0, f, door_frame_d, oh, ux, uy), "frame")
            _emit(_box_triangles(cx + ux * (ow / 2.0 - f / 2.0), cy + uy * (ow / 2.0 - f / 2.0), oz0, f, door_frame_d, oh, ux, uy), "frame")
            leaf_style = "glass" if op.get("glazed") else "door_leaf"
            leaf_alpha = 0.60 if op.get("glazed") else 1.0
            _emit(_box_triangles(cx, cy, oz0, max(0.05, ow - 2 * f), 0.048, max(0.05, oh - f), ux, uy), leaf_style, alpha=leaf_alpha)
            if op.get("opening_subtype") == "entry_single_swing" and oh > 1.25:
                h_off = (ow / 2.0 - f - 0.11) * (1.0 if str(op.get("swing_side") or "") == "left" else -1.0)
                _emit(_box_triangles(cx + ux * h_off, cy + uy * h_off, oz0 + 0.85, 0.026, 0.11, 0.42, ux, uy), "frame")

    # ── Columns, Entry Porch, Architectural Trim Bands ────────────────────
    for col in scene.get("columns") or []:
        _set_meta(col.get("id"), "column", col.get("floor_id"))
        cz = _clip_z(float(col["z_bottom_m"]), float(col["height_m"]))
        if cz:
            _emit(_box_triangles(float(col["x_m"]), float(col["y_m"]), cz[0], float(col["width_m"]), float(col["depth_m"]), cz[1]), "col_plastered")

    for tb in scene.get("storey_trim_bands") or []:
        _set_meta(tb.get("id"), "trim_band", tb.get("floor_id"))
        cz = _clip_z(float(tb["z_bottom_m"]), float(tb["height_m"]))
        if not cz:
            continue
        sx, sy = float(tb["start_m"][0]), float(tb["start_m"][1])
        ex, ey = float(tb["end_m"][0]), float(tb["end_m"][1])
        tlen = float(tb["length_m"])
        if tlen > 0.02:
            _emit(_box_triangles((sx + ex) / 2.0, (sy + ey) / 2.0, cz[0], tlen, float(tb["thickness_m"]), cz[1], (ex - sx) / tlen, (ey - sy) / tlen), "trim_band")

    for pr in scene.get("entry_porch") or []:
        _set_meta(pr.get("id"), "entry_porch", pr.get("floor_id"))
        cz = _clip_z(float(pr["z_bottom_m"]), float(pr["height_m"]))
        if not cz:
            continue
        rad = math.radians(float(pr.get("angle_deg", 0.0)))
        _emit(
            _box_triangles(float(pr["center_m"][0]), float(pr["center_m"][1]), cz[0], float(pr["width_m"]), float(pr["depth_m"]), cz[1], math.cos(rad), math.sin(rad)),
            str(pr.get("style_key") or "concrete"),
        )

    # ── Furniture (in cutaway mode & interior visibility) ──────────────────
    if show_furniture:
        for fn in scene.get("furniture") or []:
            # Every box of one fixture answers a pick with the fixture ID of the drawings.
            _set_meta(fn.get("fixture_id") or fn.get("id"), "sanitary_fixture" if fn.get("fixture_id") else "furniture",
                      fn.get("floor_id"))
            cz = _clip_z(float(fn["z_bottom_m"]), float(fn["height_m"]))
            if cz:
                _emit(
                    _box_triangles(
                        float(fn["x_m"]) + float(fn["width_m"]) / 2.0,
                        float(fn["y_m"]) + float(fn["depth_m"]) / 2.0,
                        cz[0],
                        float(fn["width_m"]),
                        float(fn["depth_m"]),
                        cz[1],
                    ),
                    str(fn.get("style_key") or "furn_wood"),
                )

    # ── Roofs, Gable Walls, Fascia, Soffit, Modern Parapet Walls & Coping ──
    if show_roof and cut_z_m is None:
        for gw in scene.get("gable_walls") or []:
            _set_meta(gw.get("id"), "gable_wall", gw.get("floor_id"))
            sx, sy = float(gw["start_m"][0]), float(gw["start_m"][1])
            ex, ey = float(gw["end_m"][0]), float(gw["end_m"][1])
            glen = float(gw["length_m"])
            if glen > 0.05:
                ux, uy = (ex - sx) / glen, (ey - sy) / glen
                t = float(gw["thickness_m"])
                _emit(
                    _extruded_profile_sz_triangles(
                        gw["profile_sz_m"], (sx - uy * t / 2.0, sy + ux * t / 2.0, float(gw["z_bottom_m"])), (ux, uy), t
                    ),
                    "wall_ext",
                )
        for rp in scene.get("roof_planes") or []:
            _set_meta(rp.get("id"), "roof", rp.get("floor_id"))
            verts = rp.get("vertices_wcs_m")
            if verts and len(verts) >= 3:
                th = float(rp.get("thickness_m", 0.12))
                pts_xy = [(float(v[0]), float(v[1])) for v in verts]
                area2 = sum(pts_xy[i][0] * pts_xy[(i + 1) % len(pts_xy)][1] - pts_xy[(i + 1) % len(pts_xy)][0] * pts_xy[i][1] for i in range(len(pts_xy)))
                ordered_v = list(verts) if area2 >= 0 else list(reversed(verts))
                ordered_xy = [(float(v[0]), float(v[1])) for v in ordered_v]
                bot = [np.array([float(v[0]), float(v[1]), float(v[2])], dtype=np.float64) for v in ordered_v]
                top = [np.array([float(v[0]), float(v[1]), float(v[2]) + th], dtype=np.float64) for v in ordered_v]
                r_tris: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
                for ia, ib, ic in _triangulate_polygon_2d(ordered_xy):
                    r_tris.append((top[ia], top[ib], top[ic]))
                    r_tris.append((bot[ia], bot[ic], bot[ib]))
                n_v = len(ordered_v)
                for i in range(n_v):
                    j = (i + 1) % n_v
                    r_tris.append((bot[i], bot[j], top[j]))
                    r_tris.append((bot[i], top[j], top[i]))
                _emit(r_tris, "roof")
            elif len(rp.get("polygon_m") or []) >= 3:
                _emit(_extruded_poly_z_triangles(rp["polygon_m"], float(rp["eave_z_m"]), float(rp.get("thickness_m", 0.15))), "roof")
        for part in scene.get("roof_details") or []:
            _set_meta(part["id"], part["kind"], part["floor_id"])
            if part["kind"] != "rain_pipe":
                _emit(_extruded_profile_sz_triangles(
                    part["profile_sz_m"], tuple(part["origin_m"]), tuple(part["direction_xy"]), part["width_m"],
                ), "frame")
                continue
            direction = np.asarray(part["direction"])
            start = np.asarray(part["origin_m"])
            end = start + part["length_m"] * direction
            radial = np.cross(direction, [1, 0, 0] if abs(direction[0]) < .9 else [0, 1, 0])
            radial = radial / np.linalg.norm(radial)
            tangent = np.cross(direction, radial)
            ring = [part["radius_m"] * (math.cos(i * math.pi / 8) * radial + math.sin(i * math.pi / 8) * tangent)
                    for i in range(16)]
            pipe_faces = []
            for a, c in zip(ring, ring[1:] + ring[:1], strict=True):
                pipe_faces.extend([(start + a, start + c, end + c), (start + a, end + c, end + a),
                                   (start, start + c, start + a), (end, end + a, end + c)])
            _emit(pipe_faces, "frame")
        for fas in scene.get("roof_fascia") or []:
            _set_meta(fas.get("id"), "roof_fascia", fas.get("floor_id"))
            sx, sy = float(fas["start_m"][0]), float(fas["start_m"][1])
            ex, ey = float(fas["end_m"][0]), float(fas["end_m"][1])
            flen = float(fas["length_m"])
            if flen > 0.05:
                _emit(_box_triangles((sx + ex) / 2.0, (sy + ey) / 2.0, float(fas["z_bottom_m"]), flen + 0.03, float(fas["thickness_m"]), float(fas["height_m"]), (ex - sx) / flen, (ey - sy) / flen), "frame")
        for sof in scene.get("roof_soffit") or []:
            _set_meta(sof.get("id"), "roof_soffit", sof.get("floor_id"))
            holes = sof.get("holes_m") or []
            if holes:
                sof_poly = Polygon(sof["exterior_m"], holes)
                if sof_poly.is_valid and not sof_poly.is_empty:
                    _emit(_slab_triangles(sof_poly, float(sof["z_bottom_m"]), float(sof["thickness_m"])), "soffit")
                    continue
            _emit(_extruded_poly_z_triangles(sof["exterior_m"], float(sof["z_bottom_m"]), float(sof["thickness_m"])), "soffit")
        for pw in scene.get("parapet_walls") or []:
            _set_meta(pw.get("id"), "parapet_wall", pw.get("floor_id"))
            sx, sy = float(pw["start_m"][0]), float(pw["start_m"][1])
            ex, ey = float(pw["end_m"][0]), float(pw["end_m"][1])
            plen = float(pw["length_m"])
            if plen > 0.05:
                ux, uy = (ex - sx) / plen, (ey - sy) / plen
                _emit(_box_triangles((sx + ex) / 2.0, (sy + ey) / 2.0, float(pw["z_bottom_m"]), plen + float(pw["thickness_m"]), float(pw["thickness_m"]), float(pw["height_m"]), ux, uy), "wall_ext")
                cap_w = float(pw.get("coping_width_m", 0.20))
                cap_h = float(pw.get("coping_height_m", 0.045))
                cap_length = float(pw.get("coping_length_m", plen + cap_w))
                cap_bottom = float(pw["z_bottom_m"]) + float(pw["height_m"]) + 0.002
                _emit(_box_triangles((sx + ex) / 2.0, (sy + ey) / 2.0, cap_bottom,
                                     cap_length, cap_w, cap_h, ux, uy), str(pw.get("coping_style_key") or "parapet_cap"))

    all_v = np.array([v for t in tris for v in t[:3]], dtype=np.float64) if tris else np.zeros((1, 3))
    return tris, all_v


# A pile without a surveyed length is shown as a short stub, as in the measured section.
PILE_STUB_M = 0.70


def _ground_beams(scene: dict[str, Any]) -> list[dict[str, Any]]:
    ground = min((float(storey["elevation_m"]) for storey in scene.get("storeys") or []), default=0.0)
    return [beam for beam in scene.get("beams") or [] if float(beam["top_z_m"]) < ground]


def _beam_triangles(beam: dict[str, Any]) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    (x0, y0), (x1, y1) = beam["start_m"], beam["end_m"]
    length = float(beam["length_m"])
    return _box_triangles((x0 + x1) / 2, (y0 + y1) / 2, float(beam["top_z_m"]) - float(beam["depth_m"]), length,
                          float(beam["width_m"]), float(beam["depth_m"]), (x1 - x0) / length, (y1 - y0) / length)


def _structure_mesh(
    scene: dict[str, Any], first_id: int,
) -> tuple[list[tuple[np.ndarray, np.ndarray, np.ndarray, str, float, int]], dict[int, tuple[str, str | None]]]:
    """Build section solids with their kind and source code, if specified."""
    solids: list[tuple[str, str | None, str, list[tuple[np.ndarray, np.ndarray, np.ndarray]]]] = []
    for beam in scene.get("beams") or []:
        solids.append(("beam", str(beam["code"]), "beam", _beam_triangles(beam)))
    for pad in scene.get("foundations") or []:
        x, y = pad["center_m"]
        solids.append(("footing", str(pad["code"]), "footing", _box_triangles(
            x, y, pad["top_z_m"] - pad["depth_m"], pad["width_m"], pad["length_m"], pad["depth_m"])))
    for pier in scene.get("pedestals") or []:
        solids.append(("pedestal", str(pier["label"]), "footing", _box_triangles(
            pier["x_m"], pier["y_m"], pier["z_bottom_m"], pier["width_m"], pier["depth_m"], pier["height_m"])))
    for pile in scene.get("piles") or []:
        shown = PILE_STUB_M if pile.get("length_requires_geotechnical_input") else float(pile["length_m"])
        solids.append(("pile", str(pile["id"]), "footing", _box_triangles(
            pile["x_m"], pile["y_m"], pile["top_z_m"] - shown, pile["diameter_m"], pile["diameter_m"], shown)))
    for board in scene.get("ceilings") or []:
        thickness = float(board["thickness_m"])
        # Historical roof closures supply the slab outline but no finish specification.
        material = board.get("material_ref")
        material_ref = (material.strip() or None) if isinstance(material, str) else None
        solids.append(("ceiling", material_ref, "ceiling", _slab_triangles(
            Polygon(board["exterior_m"], board.get("holes_m") or []), float(board["z_top_m"]) - thickness, thickness)))
    triangles: list[tuple[np.ndarray, np.ndarray, np.ndarray, str, float, int]] = []
    owners: dict[int, tuple[str, str | None]] = {}
    for identity, (kind, code, style, faces) in enumerate(solids, first_id):
        owners[identity] = (kind, code)
        triangles.extend((a, b, c, style, 1.0, identity) for a, b, c in faces)
    return triangles, owners


def _section_marks(
    image: Image.Image, cut: SectionCut, origin: np.ndarray, right: np.ndarray, up: np.ndarray,
    scale: float, cx: float, cy: float, low_z: float,
) -> Image.Image:
    """Mark the grid lines and floor levels of the measured section on its coloured cut."""
    from PIL import ImageDraw, ImageFont

    width, height = image.size
    draw = ImageDraw.Draw(image)
    radius = max(11, round(width / 85))
    font = ImageFont.load_default(size=round(radius * 1.25))
    ink = "#1c3f63"

    def pixel(station: float, z: float) -> tuple[float, float]:
        rel = cut.world(station, z) - origin
        return cx + float(rel @ right) * scale, cy - float(rel @ up) * scale

    bubble_y = min(height - radius - 3.0, pixel(0.0, low_z)[1] + radius * 2.4)
    for station, label in cut.grids:
        x, foot = pixel(station, low_z)
        draw.line((x, foot + 4, x, bubble_y - radius), fill=ink, width=2)
        draw.ellipse((x - radius, bubble_y - radius, x + radius, bubble_y + radius), fill="white", outline=ink, width=2)
        draw.text((x, bubble_y), label, fill=ink, font=font, anchor="mm")
    for level in cut.levels:
        y = pixel(0.0, level)[1]
        draw.line((width - radius * 1.5, y, width - 4, y), fill=ink, width=2)
        draw.text((width - 4, y - 3), f"{level:+.2f}", fill=ink, font=font, anchor="rd")
    return image


COORDINATION_VIEWS = ("subgrade", "sanitary", "power", "lighting", "combined")
_MEP_COLORS = {"power": "#d73838", "lighting": "#ffcf24", "sanitary": "#007b9b"}
_CONDUIT_COLORS = {"power": "#a51f1f", "lighting": "#8a6500"}


def _coordination_overlay(
    image: Image.Image, scene: dict[str, Any], view: str, origin: np.ndarray,
    right: np.ndarray, up: np.ndarray, scale: float, cx: float, cy: float,
) -> Image.Image:
    from PIL import ImageDraw, ImageFont
    from app.services.bim_lapin.scene_compiler import coordination_layers

    layers = coordination_layers(scene)
    width, height = image.size
    unit = max(1, round(width / 620))
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=max(13, int(width * .020)))

    def pixel(point: Any) -> tuple[float, float]:
        rel = np.asarray(point) - origin
        return cx + float(rel @ right) * scale, cy - float(rel @ up) * scale

    def marker(x: float, y: float, key: str) -> None:
        r = unit * 5
        box = (x-r, y-r, x+r, y+r)
        if key == "power":
            draw.rounded_rectangle(box, unit, fill=_MEP_COLORS[key], outline="white", width=unit)
        else:
            draw.ellipse(box, fill=_MEP_COLORS[key], outline="#243648", width=unit)

    if view == "subgrade":
        return image
    if view == "sanitary":
        for pipe in layers["xyz"]:
            coords = [pixel(p) for p in pipe["points"]]
            draw.line(coords, "#15374a", 5 * unit, joint="curve")
            draw.line(coords, "#00afc9", 3 * unit, joint="curve")
        for pipe in layers.get("site_routes", []):
            coords = [pixel(p) for p in pipe["points"]]
            draw.line(coords, "#ffffff", 5 * unit, joint="curve")
            draw.line(coords, "#0874ca" if pipe["system"] == "supply" else "#008379", 3 * unit, joint="curve")
        label = f"XYZ {len(layers['xyz'])}    XY ONLY {len(layers['xy'])}    MISSING Z {layers['missing_z']}"
    else:
        count = missing = 0
        for conduit in layers.get("conduits") or []:
            if view in ("combined", conduit["layer"]):
                draw.line([pixel(p) for p in conduit["points"]], _CONDUIT_COLORS[conduit["layer"]], unit, joint="curve")
        for key in (("power", "lighting") if view == "combined" else (view,)):
            for device in layers[key]:
                if device["z_m"] is None:
                    missing += 1
                    continue
                count += 1
                marker(*pixel([device["x_m"], device["y_m"], device["z_m"]]), key)
        label = f"XYZ {count}    HEIGHT PENDING {missing}"
    draw.text((width * .04, height * .018), label, font=font, fill="#213f56")
    return image


def render_sanitary_plan(scene: dict[str, Any], floor_id: str, width: int, height: int) -> bytes:
    """Separate orthographic inset. A missing invert never acquires a fictitious Z value."""
    from PIL import ImageDraw
    from app.services.bim_lapin.scene_compiler import coordination_layers

    layers = coordination_layers(scene)
    paths = [p for key in ("xyz", "xy", "site_routes") for p in layers.get(key, [])
             if p["floor_id"] == floor_id and len(p["points"]) > 1]
    fixtures = [f for f in layers["fixtures"] if f["floor_id"] == floor_id]
    walls = [w for w in scene["walls"] if w["floor_id"] == floor_id]
    pts = [p[:2] for r in paths for p in r["points"]]
    pts += [[f["x_m"], f["y_m"]] for f in fixtures]
    pts += [w[k][:2] for k in ("start_m", "end_m") for w in walls]
    image = Image.new("RGB", (width, height), "white")
    if pts:
        draw = ImageDraw.Draw(image)
        x0, y0 = np.min(pts, axis=0)
        x1, y1 = np.max(pts, axis=0)
        scale = .92 * min(width/max(.001, x1-x0), height/max(.001, y1-y0))

        def pos(p: Any) -> tuple[float, float]:
            return (width/2+(p[0]-(x1+x0)/2)*scale, height/2-(p[1]-(y1+y0)/2)*scale)

        for wall in walls:
            draw.line([pos(wall["start_m"]), pos(wall["end_m"])], "#c4ced4", max(2, round(scale*wall["thickness_m"])))
        for route in paths:
            color = {"supply": "#0874ca", "vent": "#a85b28"}.get(route["system"], "#008379")
            line = [pos(p) for p in route["points"]]
            stroke = max(2, height // 130)
            if route["basis"] == "source_xyz_centerline":
                draw.line(line, color, stroke, joint="curve")
                continue
            # A dashed projection is only a location reference. Never infer a missing height.
            for a, b in zip(line, line[1:]):
                length = math.dist(a, b)
                if not length:
                    continue
                ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
                for d in range(0, math.ceil(length), 5 * stroke):
                    end = min(length, d + 3 * stroke)
                    draw.line([(a[0]+ux*d, a[1]+uy*d), (a[0]+ux*end, a[1]+uy*end)], color, stroke)
        for fixture in fixtures:
            x, y = pos([fixture["x_m"], fixture["y_m"]])
            r = max(5, height//48)
            draw.ellipse((x-r, y-r, x+r, y+r), "white", "#123847", max(2, height//120))
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def render_scene_preview_png(
    scene: dict[str, Any],
    *,
    mode: RenderMode = "cover_shaded",
    width: int = 1280,
    height: int = 860,
    azimuth_deg: float = -42.0,
    elevation_deg: float = 24.0,
    cut_z_m: float | None = None,
    stair_min_z_m: float | None = None,
    only_stairs: bool = False,
    show_roof: bool = True,
    show_site: bool = True,
    supersample: int = 2,
    coordination_view: str | None = None,
    fit_bounds_m: tuple[tuple[float, float, float], tuple[float, float, float]] | None = None,
    section: SectionCut | None = None,
    section_report: dict[str, Any] | None = None,
    projection_out: dict[str, Any] | None = None,
) -> bytes:
    """Render a compiled `scaffold.bim_3d_scene/1` scene to crisp PNG bytes (zero Blender).

    With `section`, only the part beyond that vertical plane is shown, from the side
    of the measured drawing. `section_report` receives the materials and member codes on the cut.
    """
    if projection_out is not None:
        projection_out.clear()
    ss = max(1, min(2, int(supersample)))
    W, H = width * ss, height * ss
    palette = _PALETTE_SHADED if mode == "cover_shaded" else _PALETTE_TECH
    if mode == "clay_solid":
        palette = {k: (0.84, 0.85, 0.86) if k != "glass" else (0.66, 0.75, 0.82) for k in _PALETTE_SHADED}

    cut_elements: dict[int, dict[str, str | None]] | None = {} if section_report is not None or projection_out is not None else None
    tris, all_v = _build_scene_mesh(
        scene,
        mode=mode,
        cut_z_m=cut_z_m,
        stair_min_z_m=stair_min_z_m,
        only_stairs=only_stairs,
        show_roof=show_roof,
        show_site=show_site,
        show_furniture=(cut_z_m is not None or section is not None),
        element_meta_out=cut_elements,
    )
    if section is not None:
        extra, owners = _structure_mesh(scene, max((tri[5] for tri in tris), default=0) + 1)
        solids = [*tris, *extra]
        tris, faces = cut_faces(solids, section)
        caps, materials = fill_cut(faces.values(), section, max((tri[5] for tri in solids), default=0) + 1)
        tris.extend(caps)
        all_v = np.array([v for t in tris for v in t[:3]], dtype=np.float64) if tris else np.zeros((1, 3))
        palette = {**palette, **CUT_PALETTE, "footing": palette["concrete"], "beam": palette["concrete"]}
        azimuth_deg = math.degrees(math.atan2(-section.view[1], -section.view[0]))
        if section_report is not None:
            codes: dict[str, set[str]] = {}
            for identity in faces.keys() & owners.keys():
                kind, code = owners[identity]
                # A-12 reads its ceiling legend directly from the cut report.
                if kind == "ceiling" and code is None:
                    code = "ยังไม่ระบุวัสดุฝ้า"
                if code is not None:
                    codes.setdefault(kind, set()).add(code)
            elements: dict[str, set[str]] = {}
            for identity in faces.keys() & (cut_elements or {}).keys():
                meta = (cut_elements or {})[identity]
                elements.setdefault(str(meta["category"]), set()).add(str(meta["id"]))
            section_report.update(materials=materials, codes={kind: sorted(rows, key=lambda code: (len(code), code)) for kind, rows in codes.items()},
                                  elements={kind: sorted(rows) for kind, rows in elements.items()})

    # Background canvas
    if coordination_view is not None:
        if coordination_view not in COORDINATION_VIEWS:
            raise ValueError("Unknown coordination view")
        if coordination_view == "subgrade":
            palette = {**palette, "footing": (.10, .48, .59), "ground_beam": (.45, .72, .78)}
            for idx, beam in enumerate(_ground_beams(scene), 1):
                for a, b, c in _beam_triangles(beam):
                    tris.append((a, b, c, "ground_beam", 1.0, -idx-20000))
            for idx, pier in enumerate(scene.get("pedestals") or [], 1):
                for a, b, c in _box_triangles(pier["x_m"], pier["y_m"], pier["z_bottom_m"],
                                               pier["width_m"], pier["depth_m"], pier["height_m"]):
                    tris.append((a, b, c, "footing", 1.0, -idx-10000))
            for index, pad in enumerate(scene.get("foundations") or [], 1):
                bottom = pad["top_z_m"] - pad["depth_m"]
                x, y = pad["center_m"]
                for a, b, c in _box_triangles(x, y, bottom, pad["width_m"],
                                               pad["length_m"], pad["depth_m"]):
                    tris.append((a, b, c, "footing", 1.0, -index))
    if mode == "cover_shaded":
        y_grad = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
        top_c = np.array([0.90, 0.94, 0.98], dtype=np.float32)
        bot_c = np.array([0.99, 0.99, 1.00], dtype=np.float32)
        color_buf = np.broadcast_to((top_c * (1.0 - y_grad) + bot_c * y_grad)[:, None, :], (H, W, 3)).copy()
    else:
        color_buf = np.ones((H, W, 3), dtype=np.float32)

    overlay_points = []
    if coordination_view and coordination_view != "subgrade":
        from app.services.bim_lapin.scene_compiler import coordination_layers
        layers = coordination_layers(scene)
        if coordination_view == "sanitary":
            overlay_points = [point for pipe in layers["xyz"] + layers.get("site_routes", [])
                              for point in pipe["points"]]
        else:
            # Share the frame between electrical panels so positions can be compared.
            overlay_points = [[d["x_m"], d["y_m"], d["z_m"]] for key in ("power", "lighting")
                              for d in layers[key] if d["z_m"] is not None]
            overlay_points += [point for row in layers.get("conduits") or [] for point in row["points"]]
    if not tris and not overlay_points:
        img = Image.fromarray((color_buf * 255).clip(0, 255).astype(np.uint8)).resize((width, height), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="PNG")
        return out.getvalue()

    # Orthographic architectural isometric camera basis
    az = math.radians(azimuth_deg)
    el = math.radians(elevation_deg)
    cam_dir = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)], dtype=np.float64)
    up_world = np.array([0.0, 0.0, 1.0], dtype=np.float64)
    right = np.cross(up_world, cam_dir)
    right /= max(1e-9, float(np.linalg.norm(right)))
    up = np.cross(cam_dir, right)
    up /= max(1e-9, float(np.linalg.norm(up)))

    # Fit camera frame to building vertices (excluding oversized site pad if present)
    fit_v = all_v
    non_site = [v for t in tris if t[3] != "site" for v in t[:3]]
    if non_site:
        fit_v = np.array(non_site, dtype=np.float64)
    if overlay_points:
        fit_v = np.asarray(non_site + overlay_points, dtype=np.float64)
    if fit_bounds_m is not None:
        # A common world box keeps the scale and centre fixed across design alternatives.
        from itertools import product

        low, high = fit_bounds_m
        if not all(math.isfinite(a) and math.isfinite(b) and b > a for a, b in zip(low, high, strict=True)):
            raise ValueError("Preview bounds require finite, increasing coordinates")
        fit_v = np.asarray(list(product(*zip(low, high, strict=True))), dtype=np.float64)
    center = (fit_v.min(axis=0) + fit_v.max(axis=0)) / 2.0
    rel_fit = fit_v - center
    px_fit = rel_fit @ right
    py_fit = rel_fit @ up
    span_x = max(1.0, float(px_fit.max() - px_fit.min()))
    span_y = max(1.0, float(py_fit.max() - py_fit.min()))
    margin = 0.84 if mode == "cover_shaded" else 0.86
    scale = min((W * margin) / span_x, (H * margin) / span_y)
    cx_img = W / 2.0 - float((px_fit.max() + px_fit.min()) / 2.0) * scale
    cy_img = H / 2.0 + float((py_fit.max() + py_fit.min()) / 2.0) * scale

    if projection_out is not None:
        projection_out.update(center=center.tolist(), right=right.tolist(), up=up.tolist(),
                              scale=scale / ss, cx=cx_img / ss, cy=cy_img / ss)

    z_buf = np.full((H, W), -1e18, dtype=np.float64)
    n_buf = np.zeros((H, W, 3), dtype=np.float32)
    id_buf = np.zeros((H, W), dtype=np.int32)

    # Thai afternoon sun + sky fill directional vectors
    sun = np.array([0.55, -0.45, 0.70], dtype=np.float64)
    sun /= float(np.linalg.norm(sun))
    fill = np.array([-0.50, 0.60, 0.62], dtype=np.float64)
    fill /= float(np.linalg.norm(fill))

    glass_mask = np.zeros((H, W), dtype=bool) if projection_out is not None else None
    opaque = [t for t in tris if t[4] >= 0.99]
    translucent = [t for t in tris if t[4] < 0.99]

    def _rasterize(tri_list: list[tuple[np.ndarray, np.ndarray, np.ndarray, str, float, int]], is_glass: bool) -> None:
        for v0, v1, v2, style, alpha, oid in tri_list:
            normal = np.cross(v1 - v0, v2 - v0)
            nlen = float(np.linalg.norm(normal))
            if nlen < 1e-10:
                continue
            normal /= nlen
            # Flip normal toward camera for double-sided architectural planes
            if float(np.dot(normal, cam_dir)) < 0.0:
                normal = -normal

            p0, p1, p2 = v0 - center, v1 - center, v2 - center
            x0, y0, d0 = float(p0 @ right) * scale + cx_img, cy_img - float(p0 @ up) * scale, float(p0 @ cam_dir)
            x1, y1, d1 = float(p1 @ right) * scale + cx_img, cy_img - float(p1 @ up) * scale, float(p1 @ cam_dir)
            x2, y2, d2 = float(p2 @ right) * scale + cx_img, cy_img - float(p2 @ up) * scale, float(p2 @ cam_dir)

            min_x = max(0, int(math.floor(min(x0, x1, x2))))
            max_x = min(W - 1, int(math.ceil(max(x0, x1, x2))))
            min_y = max(0, int(math.floor(min(y0, y1, y2))))
            max_y = min(H - 1, int(math.ceil(max(y0, y1, y2))))
            if min_x > max_x or min_y > max_y:
                continue

            denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(denom) < 1e-6:
                continue

            xs = np.arange(min_x, max_x + 1, dtype=np.float64)[None, :] + 0.5
            ys = np.arange(min_y, max_y + 1, dtype=np.float64)[:, None] + 0.5
            w0 = ((y1 - y2) * (xs - x2) + (x2 - x1) * (ys - y2)) / denom
            w1 = ((y2 - y0) * (xs - x2) + (x0 - x2) * (ys - y2)) / denom
            w2 = 1.0 - w0 - w1
            inside = (w0 >= -1e-5) & (w1 >= -1e-5) & (w2 >= -1e-5)
            if not np.any(inside):
                continue

            depth = w0 * d0 + w1 * d1 + w2 * d2
            sub_z = z_buf[min_y : max_y + 1, min_x : max_x + 1]
            vis = inside & (depth > sub_z + (1e-4 if is_glass else 0.0))
            if not np.any(vis):
                continue

            base = np.array(palette.get(style, (0.85, 0.85, 0.85)), dtype=np.float32)
            if style in CUT_PALETTE:
                # A cut face keeps the colour of the legend from every direction.
                col = base
            elif mode in ("cover_shaded", "clay_solid"):
                ndotl = max(0.0, float(np.dot(normal, sun)))
                ndotf = max(0.0, float(np.dot(normal, fill)))
                sky = 0.5 + 0.5 * float(normal[2])
                shade = 0.44 + 0.44 * ndotl + 0.14 * ndotf + 0.08 * sky
                if style == "glass":
                    # Specular sky highlight on glazing
                    shade = 0.78 + 0.28 * sky
                col = np.clip(base * shade, 0.0, 1.0)
            else:
                # Crisp white/light-grey technical hidden-line shading
                ndotl = max(0.0, float(np.dot(normal, sun)))
                shade = 0.84 + 0.16 * ndotl
                col = np.clip(base * shade, 0.0, 1.0)

            sub_col = color_buf[min_y : max_y + 1, min_x : max_x + 1]
            if is_glass:
                if glass_mask is not None:
                    glass_mask[min_y : max_y + 1, min_x : max_x + 1][vis] = True
                sub_col[vis] = sub_col[vis] * (1.0 - alpha) + col * alpha
            else:
                sub_z[vis] = depth[vis]
                sub_col[vis] = col
                n_buf[min_y : max_y + 1, min_x : max_x + 1][vis] = normal.astype(np.float32)
                id_buf[min_y : max_y + 1, min_x : max_x + 1][vis] = oid

    _rasterize(opaque, is_glass=False)
    _rasterize(translucent, is_glass=True)

    # ── Crisp Architectural Silhouette & Crease Edge Detection (Revit/BIM look) ──
    valid = id_buf > 0
    z_clean = np.where(valid, z_buf, 0.0)
    # Depth discontinuity edges
    dz_x = np.abs(np.diff(z_clean, axis=1, prepend=z_clean[:, :1]))
    dz_y = np.abs(np.diff(z_clean, axis=0, prepend=z_clean[:1, :]))
    depth_edge = (dz_x > 0.18) | (dz_y > 0.18)
    # Normal crease edges (corners of walls, roof ridges, steps, windows)
    dn_x = np.linalg.norm(np.diff(n_buf, axis=1, prepend=n_buf[:, :1, :]), axis=2)
    dn_y = np.linalg.norm(np.diff(n_buf, axis=0, prepend=n_buf[:1, :, :]), axis=2)
    normal_edge = (dn_x > 0.35) | (dn_y > 0.35)
    # Object boundary edges (frames, trim bands, tread caps)
    id_edge = (id_buf != np.roll(id_buf, 1, axis=1)) | (id_buf != np.roll(id_buf, 1, axis=0))
    id_edge[:, 0] = False
    id_edge[0, :] = False

    if mode == "cover_shaded":
        strong_edge = depth_edge | normal_edge
        subtle_edge = id_edge & ~strong_edge
        ink_strong = np.array([0.14, 0.16, 0.20], dtype=np.float32)
        ink_subtle = np.array([0.26, 0.29, 0.34], dtype=np.float32)
        color_buf[strong_edge] = color_buf[strong_edge] * 0.35 + ink_strong * 0.65
        color_buf[subtle_edge] = color_buf[subtle_edge] * 0.68 + ink_subtle * 0.32
    else:
        edge_mask = depth_edge | normal_edge | id_edge
        ink_tech = np.array([0.10, 0.12, 0.15], dtype=np.float32)
        color_buf[edge_mask] = ink_tech

    if projection_out is not None:
        slab_ids = [oid for oid, meta in (cut_elements or {}).items() if meta['category'] == 'slab']
        safe = np.isin(id_buf, slab_ids) & (n_buf[:, :, 2] > 0.99)
        safe &= ~(depth_edge | normal_edge | id_edge)
        if glass_mask is not None:
            safe &= ~glass_mask
        # All supersamples must be clear; expand obstacles for resampling/sharpening.
        safe = safe.reshape(height, ss, width, ss).all(axis=(1, 3))
        projection_out['label_safe'] = Image.fromarray(safe.astype(np.uint8) * 255).filter(ImageFilter.MinFilter(7))

    raw_img = Image.fromarray((color_buf * 255.0).clip(0, 255).astype(np.uint8), mode="RGB")
    if ss > 1:
        raw_img = raw_img.resize((width, height), Image.Resampling.LANCZOS)
    if mode == "technical_hidden_line":
        raw_img = raw_img.filter(ImageFilter.SHARPEN)
    if coordination_view:
        if coordination_view != "subgrade":
            raw_img = Image.blend(raw_img, Image.new("RGB", raw_img.size, "white"), 0.61)
        raw_img = _coordination_overlay(raw_img, scene, coordination_view, center, right, up,
                                        scale/ss, cx_img/ss, cy_img/ss)

    if section is not None:
        raw_img = _section_marks(raw_img, section, center, right, up, scale/ss, cx_img/ss, cy_img/ss,
                                 float(fit_v[:, 2].min()))

    out = io.BytesIO()
    raw_img.save(out, format="PNG", optimize=True)
    return out.getvalue()
