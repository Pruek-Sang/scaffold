"""Compile a frozen DesignRun snapshot into a right-handed SI 3D BIM scene graph.

Preserves exact World Coordinate System (WCS) parity (< 0.1 mm) with FLR-PLAN-DXF.
Automatically uses Civil Level 2 multi-storey structural geometry (columns_v2,
beams_v2, foundations_v2) when present, falling back gracefully to legacy V1 geometry.

Handles all residential architectural & structural cases cleanly:
- 1D collinear wall decomposition (0 coplanar overlaps / 0 Z-fighting) + L/T corner joins
- Authoritative `position_along_wall_m` (start-edge -> center) opening placement
- True open passages (`opening_type == "opening"`, `vehicle_open_front`, `stair_passage`)
  emitted as voids only without blocking door leaves
- Multi-storey pedestals (`PED-*`) connecting Floor-1 columns to Pad/Combined/Pile-Cap footings
- Top-storey roof tie beams (`RB-*`), king posts (`KP-*`) trimmed to roof soffit,
  ridge/hip cap members, and gable/mono-pitch closure walls
- Full 3D stepped staircases (`stair_geometry` + legacy fallback) & automatic upper-slab void cuts
- Top-storey ceilings, room `IfcSpace` volumes, and `IfcSite` parcel ground pad
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

from shapely.geometry import MultiPolygon, Point, Polygon, box

_COLLINEAR_ANGLE_TOL_RAD = 0.006
_COLLINEAR_DIST_TOL_M = 0.008
_MIN_WALL_LEN_M = 0.02


def _canonical_line_basis(x1: float, y1: float, x2: float, y2: float) -> tuple[float, float, float, float, float, float]:
    """Return canonical unit vector (ux, uy) in [0, pi), normal (nx, ny), angle, and signed offset d."""
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    ang = math.atan2(uy, ux) % math.pi
    if ang >= math.pi - 1e-4 or ang <= 1e-4:
        ang = 0.0
        ux, uy = 1.0, 0.0
    elif ux < -1e-9 or (abs(ux) <= 1e-9 and uy < 0.0):
        ux, uy = -ux, -uy
    nx, ny = -uy, ux
    offset_d = nx * x1 + ny * y1
    return ux, uy, nx, ny, ang, offset_d


def _resolve_opening_kind(op: dict[str, Any]) -> str:
    raw_type = str(op.get("opening_type") or "door").strip().lower()
    subtype = str(op.get("opening_subtype") or "").strip().lower()
    if "win" in raw_type:
        return "window"
    if raw_type == "opening" or subtype in {
        "vehicle_open_front",
        "stair_passage",
        "archway",
        "cased_opening",
        "open_passage",
    }:
        return "opening"
    return "door"


def _canonicalize_walls_and_openings(
    raw_walls: list[dict[str, Any]],
    raw_openings: list[dict[str, Any]],
    storey_by_id: dict[str, dict[str, Any]],
    ground_storey: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Merge coplanar overlapping walls via 1D interval decomposition, trim L/T junctions, and place openings."""
    # ── 1. Parse raw walls ────────────────────────────────────────────────
    parsed_raw_walls: list[dict[str, Any]] = []
    raw_wall_by_id: dict[str, dict[str, Any]] = {}
    for idx, w in enumerate(raw_walls):
        fid = str(w.get("floor_id") or ground_storey["id"])
        st = storey_by_id.get(fid, ground_storey)
        x1, y1 = float(w["start_x_m"]), float(w["start_y_m"])
        x2, y2 = float(w["end_x_m"]), float(w["end_y_m"])
        length = math.hypot(x2 - x1, y2 - y1)
        if length <= _MIN_WALL_LEN_M:
            continue
        wid = str(w.get("id") or f"wall-raw-{idx}")
        row = {
            "id": wid,
            "floor_id": st["id"],
            "floor_number": st["floor_number"],
            "start_m": [round(x1, 4), round(y1, 4)],
            "end_m": [round(x2, 4), round(y2, 4)],
            "length_m": length,
            "thickness_m": max(0.05, float(w.get("thickness_m", 0.15))),
            "height_m": max(0.50, float(w.get("height_m", 2.80))),
            "z_bottom_m": st["elevation_m"],
            "wall_type_code": str(w.get("wall_type_code") or "wall_brick_100"),
            "is_exterior": bool(w.get("is_exterior", False)),
        }
        parsed_raw_walls.append(row)
        raw_wall_by_id[wid] = row

    # ── 2. Group collinear walls per floor and decompose into non-overlapping 1D intervals ──
    groups: list[dict[str, Any]] = []
    for rw in parsed_raw_walls:
        sx, sy = rw["start_m"]
        ex, ey = rw["end_m"]
        ux, uy, nx, ny, ang, off_d = _canonical_line_basis(sx, sy, ex, ey)
        matched_group: dict[str, Any] | None = None
        for grp in groups:
            if grp["floor_id"] != rw["floor_id"]:
                continue
            ang_diff = abs(grp["ang"] - ang)
            ang_diff = min(ang_diff, math.pi - ang_diff)
            if ang_diff <= _COLLINEAR_ANGLE_TOL_RAD:
                # Re-project midpoint onto group's normal for exact perpendicular distance
                mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
                perp_dist = abs(grp["nx"] * mx + grp["ny"] * my - grp["off_d"])
                if perp_dist <= _COLLINEAR_DIST_TOL_M:
                    matched_group = grp
                    break
        if matched_group is None:
            matched_group = {
                "floor_id": rw["floor_id"],
                "floor_number": rw["floor_number"],
                "z_bottom_m": rw["z_bottom_m"],
                "ux": ux,
                "uy": uy,
                "nx": nx,
                "ny": ny,
                "ang": ang,
                "off_d": off_d,
                "items": [],
            }
            groups.append(matched_group)
        s0 = matched_group["ux"] * sx + matched_group["uy"] * sy
        s1 = matched_group["ux"] * ex + matched_group["uy"] * ey
        if s0 > s1:
            s0, s1 = s1, s0
        matched_group["items"].append((s0, s1, rw))

    canonical_walls: list[dict[str, Any]] = []
    for grp in groups:
        ux, uy = grp["ux"], grp["uy"]
        nx, ny, off_d = grp["nx"], grp["ny"], grp["off_d"]
        raw_pts = sorted(pt for s0, s1, _ in grp["items"] for pt in (s0, s1))
        # Cluster breakpoints within 2 mm
        pts: list[float] = []
        for p in raw_pts:
            if not pts or abs(p - pts[-1]) > 0.002:
                pts.append(p)

        elementary: list[dict[str, Any]] = []
        for a, b in zip(pts, pts[1:], strict=False):
            if b - a <= _MIN_WALL_LEN_M:
                continue
            mid = 0.5 * (a + b)
            covering = [rw for s0, s1, rw in grp["items"] if s0 <= mid + 0.002 and s1 >= mid - 0.002]
            if not covering:
                continue
            # Sort deterministically by wall id
            covering.sort(key=lambda r: r["id"])
            thickness = round(max(r["thickness_m"] for r in covering), 4)
            height = round(max(r["height_m"] for r in covering), 4)
            # Shared between >= 2 rooms => interior partition wall
            is_ext = False if len(covering) >= 2 else bool(covering[0]["is_exterior"])
            preferred = max(covering, key=lambda r: (r["is_exterior"], r["thickness_m"], r["id"]))
            elementary.append(
                {
                    "s0": a,
                    "s1": b,
                    "thickness_m": thickness,
                    "height_m": height,
                    "is_exterior": is_ext,
                    "wall_type_code": preferred["wall_type_code"],
                    "source_wall_ids": [r["id"] for r in covering],
                }
            )

        # Merge adjacent elementary intervals with identical physical properties
        merged: list[dict[str, Any]] = []
        for seg in elementary:
            if (
                merged
                and abs(merged[-1]["s1"] - seg["s0"]) <= 0.003
                and abs(merged[-1]["thickness_m"] - seg["thickness_m"]) < 1e-4
                and abs(merged[-1]["height_m"] - seg["height_m"]) < 1e-4
                and merged[-1]["is_exterior"] == seg["is_exterior"]
                and merged[-1]["wall_type_code"] == seg["wall_type_code"]
            ):
                merged[-1]["s1"] = seg["s1"]
                merged[-1]["source_wall_ids"] = sorted(set(merged[-1]["source_wall_ids"] + seg["source_wall_ids"]))
            else:
                merged.append(seg)

        for seg_idx, seg in enumerate(merged):
            s0, s1 = seg["s0"], seg["s1"]
            x1 = ux * s0 + nx * off_d
            y1 = uy * s0 + ny * off_d
            x2 = ux * s1 + nx * off_d
            y2 = uy * s1 + ny * off_d
            length = s1 - s0
            base_id = seg["source_wall_ids"][0]
            cid = base_id if seg_idx == 0 else f"{base_id}-m{seg_idx}"
            canonical_walls.append(
                {
                    "id": cid,
                    "floor_id": grp["floor_id"],
                    "floor_number": grp["floor_number"],
                    "start_m": [round(x1, 4), round(y1, 4)],
                    "end_m": [round(x2, 4), round(y2, 4)],
                    "length_m": round(length, 4),
                    "thickness_m": seg["thickness_m"],
                    "height_m": seg["height_m"],
                    "z_bottom_m": grp["z_bottom_m"],
                    "wall_type_code": seg["wall_type_code"],
                    "is_exterior": seg["is_exterior"],
                    "source_wall_ids": seg["source_wall_ids"],
                    "_ux": ux,
                    "_uy": uy,
                    "_ang": grp["ang"],
                }
            )

    # Ensure unique canonical wall IDs even across distinct lines
    seen_wids: set[str] = set()
    for cw in canonical_walls:
        base = cw["id"]
        if base in seen_wids:
            suffix = 1
            while f"{base}-u{suffix}" in seen_wids:
                suffix += 1
            cw["id"] = f"{base}-u{suffix}"
        seen_wids.add(cw["id"])

    # ── 3. Pre-project raw openings to WCS center so corner cleanup never clips an opening ──
    pre_openings: list[dict[str, Any]] = []
    for idx, op in enumerate(raw_openings):
        wid = str(op.get("wall_segment_id") or "")
        raw_w = raw_wall_by_id.get(wid)
        fid = str(op.get("floor_id") or (raw_w["floor_id"] if raw_w else ground_storey["id"]))
        st = storey_by_id.get(fid, ground_storey)
        kind = _resolve_opening_kind(op)
        default_w = 1.20 if kind == "window" else (1.00 if kind == "opening" else 0.90)
        default_h = 1.10 if kind == "window" else (2.40 if kind == "opening" else 2.05)
        default_sill = 0.90 if kind == "window" else 0.0
        width_m = max(0.25, round(float(op.get("width_m", default_w)), 4))
        height_m = max(0.25, round(float(op.get("height_m", default_h)), 4))
        sill_m = max(0.0, round(float(op.get("sill_height_m", default_sill)), 4))

        # Authoritative SCAFFOLD schema: `position_along_wall_m` is start edge along raw host wall
        if raw_w is not None:
            sx, sy = raw_w["start_m"]
            ex, ey = raw_w["end_m"]
            rlen = raw_w["length_m"]
            rux, ruy = (ex - sx) / rlen, (ey - sy) / rlen
            if op.get("position_along_wall_m") is not None:
                start_edge = float(op["position_along_wall_m"])
                center_dist = start_edge + width_m / 2.0
            elif op.get("offset_along_wall_m") is not None:
                center_dist = float(op["offset_along_wall_m"])
            else:
                center_dist = rlen / 2.0
            cx = sx + rux * center_dist
            cy = sy + ruy * center_dist
            raw_dir = (rux, ruy)
        else:
            cx = float(op.get("x_m", 0.0))
            cy = float(op.get("y_m", 0.0))
            raw_dir = None

        raw_props = op.get("properties")
        props: dict[str, Any] = raw_props if isinstance(raw_props, dict) else {}
        raw_asm = props.get("assembly_profile")
        asm: dict[str, Any] = raw_asm if isinstance(raw_asm, dict) else {}
        frame_face_m = round(float(asm.get("frame_face_mm", 45.0 if kind == "window" else 50.0)) / 1000.0, 4)
        panel_count = int(asm.get("panel_count", 2 if kind == "window" else 1))
        glazed = bool(asm.get("glazed", kind == "window"))

        pre_openings.append(
            {
                "id": str(op.get("id") or f"opening-{idx}"),
                "raw_wall_id": wid,
                "floor_id": st["id"],
                "floor_number": st["floor_number"],
                "elevation_m": st["elevation_m"],
                "opening_type": kind,
                "opening_subtype": str(op.get("opening_subtype") or ""),
                "swing_side": str(op.get("swing_side") or ""),
                "swing_direction": str(op.get("swing_direction") or ""),
                "code": str(
                    op.get("opening_code")
                    or op.get("code")
                    or ("W1" if kind == "window" else ("OP1" if kind == "opening" else "D1"))
                ),
                "raw_cx": cx,
                "raw_cy": cy,
                "raw_dir": raw_dir,
                "width_m": width_m,
                "height_m": height_m,
                "sill_m": sill_m,
                "frame_face_m": max(0.025, min(0.10, frame_face_m)),
                "panel_count": max(1, panel_count),
                "glazed": glazed,
            }
        )

    # Map each pre-opening to its best canonical wall before corner trimming
    walls_by_floor: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for cw in canonical_walls:
        walls_by_floor[cw["floor_id"]].append(cw)

    def _find_canonical_host(po: dict[str, Any]) -> dict[str, Any] | None:
        candidates = walls_by_floor.get(po["floor_id"], [])
        if not candidates:
            return None
        cx, cy = po["raw_cx"], po["raw_cy"]
        best: dict[str, Any] | None = None
        best_score = (999, 1e9)
        for cw in candidates:
            sx, sy = cw["start_m"]
            ux, uy = cw["_ux"], cw["_uy"]
            clen = cw["length_m"]
            # Check direction compatibility when raw host direction is known
            if po["raw_dir"] is not None:
                dot = abs(ux * po["raw_dir"][0] + uy * po["raw_dir"][1])
                if dot < 0.90:
                    continue
            proj = (cx - sx) * ux + (cy - sy) * uy
            perp = abs(-(cx - sx) * uy + (cy - sy) * ux)
            outside = max(0.0, -proj, proj - clen)
            dist = math.hypot(perp, outside)
            if dist > 0.20:
                continue
            is_direct = 0 if po["raw_wall_id"] in cw["source_wall_ids"] else 1
            score = (is_direct, dist)
            if score < best_score:
                best_score = score
                best = cw
        return best

    # Track opening clearances along each canonical wall so corner trims never invade openings
    min_op_start_by_cw: dict[str, float] = {}
    max_op_end_by_cw: dict[str, float] = {}
    matched_host_by_op: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
    for po in pre_openings:
        host = _find_canonical_host(po)
        matched_host_by_op.append((po, host))
        if host is not None:
            sx, sy = host["start_m"]
            t_c = (po["raw_cx"] - sx) * host["_ux"] + (po["raw_cy"] - sy) * host["_uy"]
            t0 = t_c - po["width_m"] / 2.0
            t1 = t_c + po["width_m"] / 2.0
            cid = host["id"]
            min_op_start_by_cw[cid] = min(min_op_start_by_cw.get(cid, host["length_m"]), t0)
            max_op_end_by_cw[cid] = max(max_op_end_by_cw.get(cid, 0.0), t1)

    # ── 4. Clean L-corners (flush miter) and T-junctions (butt-trim interior walls) ──
    for fid, fl_walls in walls_by_floor.items():
        _ = fid
        for idx_i, wi in enumerate(fl_walls):
            ux_i, uy_i = wi["_ux"], wi["_uy"]
            s_delta = 0.0  # >0 shortens start, <0 extends start
            e_delta = 0.0  # >0 shortens end, <0 extends end

            # Detect whether another collinear wall already continues from start or end
            start_has_collinear_neighbor = False
            end_has_collinear_neighbor = False
            for idx_k, wk in enumerate(fl_walls):
                if idx_k == idx_i:
                    continue
                if abs(ux_i * wk["_ux"] + uy_i * wk["_uy"]) < 0.99:
                    continue
                for pt_k in (wk["start_m"], wk["end_m"]):
                    if math.hypot(wi["start_m"][0] - pt_k[0], wi["start_m"][1] - pt_k[1]) <= 0.015:
                        start_has_collinear_neighbor = True
                    if math.hypot(wi["end_m"][0] - pt_k[0], wi["end_m"][1] - pt_k[1]) <= 0.015:
                        end_has_collinear_neighbor = True

            for idx_j, wj in enumerate(fl_walls):
                if idx_i == idx_j:
                    continue
                ux_j, uy_j = wj["_ux"], wj["_uy"]
                # Must be near-perpendicular (between 75 and 105 deg)
                if abs(ux_i * ux_j + uy_i * uy_j) > 0.25:
                    continue
                sx_j, sy_j = wj["start_m"]
                len_j = wj["length_m"]

                for is_start, pt in ((True, wi["start_m"]), (False, wi["end_m"])):
                    has_col_nbr = start_has_collinear_neighbor if is_start else end_has_collinear_neighbor
                    px, py = pt
                    proj_j = (px - sx_j) * ux_j + (py - sy_j) * uy_j
                    perp_j = abs(-(px - sx_j) * uy_j + (py - sy_j) * ux_j)
                    if perp_j > 0.012:
                        continue
                    at_j_end = abs(proj_j) <= 0.012 or abs(proj_j - len_j) <= 0.012
                    in_j_interior = 0.012 < proj_j < len_j - 0.012

                    if in_j_interior and not has_col_nbr:
                        # T-junction: butt-trim wi inward by half of wj's thickness (0 overlap)
                        trim = wj["thickness_m"] / 2.0
                        if is_start:
                            s_delta = max(s_delta, trim)
                        else:
                            e_delta = max(e_delta, trim)
                    elif at_j_end and not has_col_nbr:
                        # True L-corner: higher-priority wall extends +wj.t/2, lower-priority trims -wj.t/2
                        pri_i = (wi["is_exterior"], wi["thickness_m"], -wi["_ang"], wi["length_m"], wi["id"])
                        pri_j = (wj["is_exterior"], wj["thickness_m"], -wj["_ang"], wj["length_m"], wj["id"])
                        half_t = wj["thickness_m"] / 2.0
                        if pri_i > pri_j:
                            if is_start:
                                s_delta = min(s_delta, -half_t)
                            else:
                                e_delta = min(e_delta, -half_t)
                        else:
                            if is_start:
                                s_delta = max(s_delta, half_t)
                            else:
                                e_delta = max(e_delta, half_t)

            # Guard trims so we never clip an opening or shrink wall below 0.15 m
            cid = wi["id"]
            if s_delta > 0.0 and cid in min_op_start_by_cw:
                s_delta = min(s_delta, max(0.0, min_op_start_by_cw[cid] - 0.01))
            if e_delta > 0.0 and cid in max_op_end_by_cw:
                e_delta = min(e_delta, max(0.0, (wi["length_m"] - max_op_end_by_cw[cid]) - 0.01))

            new_len = wi["length_m"] - s_delta - e_delta
            if new_len >= 0.15 and (abs(s_delta) > 1e-4 or abs(e_delta) > 1e-4):
                sx, sy = wi["start_m"]
                ex, ey = wi["end_m"]
                wi["start_m"] = [round(sx + ux_i * s_delta, 4), round(sy + uy_i * s_delta, 4)]
                wi["end_m"] = [round(ex - ux_i * e_delta, 4), round(ey - uy_i * e_delta, 4)]
                wi["length_m"] = round(new_len, 4)

    # ── 5. Finalize openings on trimmed canonical walls (clamped & deduplicated) ──
    final_openings: list[dict[str, Any]] = []
    seen_opening_keys: list[tuple[str, str, float, float]] = []
    for po, host in matched_host_by_op:
        if host is not None:
            sx, sy = host["start_m"]
            ux, uy = host["_ux"], host["_uy"]
            hlen = host["length_m"]
            h_wall = host["height_m"]
            thick_m = host["thickness_m"]
            width_m = min(po["width_m"], max(0.20, hlen - 0.01))
            t_center = (po["raw_cx"] - sx) * ux + (po["raw_cy"] - sy) * uy
            min_c = width_m / 2.0 + 0.005
            max_c = hlen - width_m / 2.0 - 0.005
            if min_c <= max_c:
                t_center = max(min_c, min(max_c, t_center))
            else:
                t_center = hlen / 2.0
            sill_m = min(po["sill_m"], max(0.0, h_wall - 0.25))
            height_m = min(po["height_m"], max(0.20, h_wall - sill_m - 0.01))

            # Deduplicate overlapping openings on the same canonical wall
            dup = any(
                k_fid == po["floor_id"]
                and k_wid == host["id"]
                and abs(k_tc - t_center) < 0.08
                and abs(k_sill - sill_m) < 0.08
                for k_fid, k_wid, k_tc, k_sill in seen_opening_keys
            )
            if dup:
                continue
            seen_opening_keys.append((po["floor_id"], host["id"], t_center, sill_m))

            cx = round(sx + ux * t_center, 4)
            cy = round(sy + uy * t_center, 4)
            angle_deg = round(math.degrees(math.atan2(uy, ux)), 3)
            pos_edge = round(t_center - width_m / 2.0, 4)
            local_x_from_wall_mid = round(t_center - hlen / 2.0, 4)
            host_id: str | None = host["id"]
        else:
            cx = round(po["raw_cx"], 4)
            cy = round(po["raw_cy"], 4)
            angle_deg = 0.0
            width_m = po["width_m"]
            height_m = po["height_m"]
            sill_m = po["sill_m"]
            thick_m = 0.15
            pos_edge = 0.0
            local_x_from_wall_mid = 0.0
            host_id = None

        final_openings.append(
            {
                "id": po["id"],
                "host_wall_id": host_id,
                "floor_id": po["floor_id"],
                "floor_number": po["floor_number"],
                "opening_type": po["opening_type"],
                "opening_subtype": po["opening_subtype"],
                "swing_side": po["swing_side"],
                "swing_direction": po["swing_direction"],
                "code": po["code"],
                "center_m": [cx, cy],
                "position_along_wall_m": pos_edge,
                "offset_along_wall_m": round(pos_edge + width_m / 2.0, 4),
                "local_x_on_wall_m": local_x_from_wall_mid,
                "angle_deg": angle_deg,
                "width_m": round(width_m, 4),
                "height_m": round(height_m, 4),
                "sill_m": round(sill_m, 4),
                "z_bottom_m": round(po["elevation_m"] + sill_m, 4),
                "wall_thickness_m": thick_m,
                "frame_face_m": po["frame_face_m"],
                "panel_count": po["panel_count"],
                "glazed": po["glazed"],
            }
        )

    # Strip internal scratch keys from canonical walls
    clean_walls = [{k: v for k, v in cw.items() if not k.startswith("_")} for cw in canonical_walls]
    return clean_walls, final_openings


def _roof_elevation_at_xy(x: float, y: float, roof_planes: list[dict[str, Any]]) -> float | None:
    """Evaluate exact underside (soffit) Z elevation of any solved or fallback roof at world (x, y)."""
    pt = Point(x, y)
    z_hits: list[float] = []
    for rp in roof_planes:
        verts = rp.get("vertices_wcs_m")
        normal = rp.get("normal")
        if verts and normal and len(verts) >= 3:
            nx, ny, nz = float(normal[0]), float(normal[1]), float(normal[2])
            if abs(nz) < 1e-6:
                continue
            poly = Polygon([(float(v[0]), float(v[1])) for v in verts])
            if poly.is_valid and poly.buffer(0.06).contains(pt):
                p0 = verts[0]
                z = float(p0[2]) - (nx * (x - float(p0[0])) + ny * (y - float(p0[1]))) / nz
                z_hits.append(z)
        else:
            poly_xy = rp.get("polygon_m") or []
            if len(poly_xy) >= 3:
                poly = Polygon([(float(p[0]), float(p[1])) for p in poly_xy])
                if poly.is_valid and poly.buffer(0.06).contains(pt):
                    z_hits.append(float(rp["eave_z_m"]))
    return min(z_hits) if z_hits else None


def _subtract_void_from_slab(slab: dict[str, Any], void_poly: Polygon) -> list[dict[str, Any]]:
    """Subtract a stair stairwell void polygon from a slab region, returning updated slab dict(s)."""
    ext = slab["exterior_m"]
    holes = slab.get("holes_m") or []
    if len(ext) < 3 or not void_poly.is_valid or void_poly.area <= 0.05:
        return [slab]
    slab_poly = Polygon(ext, holes)
    if not slab_poly.is_valid:
        slab_poly = slab_poly.buffer(0.0)
    inter = slab_poly.intersection(void_poly)
    if inter.is_empty or inter.area <= 0.05:
        return [slab]
    diff = slab_poly.difference(void_poly)
    if diff.is_empty:
        return [slab]

    parts: list[Polygon] = []
    if isinstance(diff, Polygon):
        parts = [diff]
    elif isinstance(diff, MultiPolygon):
        parts = [p for p in diff.geoms if p.area > 0.05]
    else:
        return [slab]

    out: list[dict[str, Any]] = []
    for p_idx, part in enumerate(parts, start=1):
        new_ext = [[round(float(x), 4), round(float(y), 4)] for x, y in list(part.exterior.coords)[:-1]]
        new_holes = [
            [[round(float(x), 4), round(float(y), 4)] for x, y in list(ring.coords)[:-1]]
            for ring in part.interiors
            if len(ring.coords) >= 4
        ]
        if len(new_ext) < 3:
            continue
        out.append(
            {
                **slab,
                "id": slab["id"] if p_idx == 1 else f"{slab['id']}-p{p_idx}",
                "exterior_m": new_ext,
                "holes_m": new_holes,
            }
        )
    return out or [slab]


def _build_stairs_and_voids(
    stair_shafts: list[dict[str, Any]],
    storeys: list[dict[str, Any]],
    storey_by_id: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[tuple[int, Polygon]]]:
    """Compile full 3D stair flights, landings, railings, and upper-floor slab void polygons."""
    stairs: list[dict[str, Any]] = []
    upper_voids: list[tuple[int, Polygon]] = []
    storey_by_num = {s["floor_number"]: s for s in storeys}
    ground_storey = storeys[0]

    for s_idx, shaft in enumerate(stair_shafts, start=1):
        fid = str(shaft.get("floor_id") or ground_storey["id"])
        st = storey_by_id.get(fid, ground_storey)
        fl_num = st["floor_number"]
        upper_st = storey_by_num.get(fl_num + 1)
        if upper_st is None:
            # Never emit a stair climbing into open air above the top storey
            continue
        upper_z = upper_st["elevation_m"]
        raw_s_props = shaft.get("properties")
        s_props: dict[str, Any] = raw_s_props if isinstance(raw_s_props, dict) else {}
        raw_sg = s_props.get("stair_geometry")
        sg: dict[str, Any] | None = raw_sg if isinstance(raw_sg, dict) else None

        stair_id = str(shaft.get("id") or f"stair-F{fl_num}-{s_idx}")
        flights_out: list[dict[str, Any]] = []
        landings_out: list[dict[str, Any]] = []
        railings_out: list[dict[str, Any]] = []

        if sg and sg.get("flights"):
            rise_m = float(sg.get("rise_mm", 176.5)) / 1000.0
            for f_obj in sg.get("flights") or []:
                f_id = str(f_obj.get("id") or f"FLIGHT-{len(flights_out) + 1}")
                start_z = float(f_obj.get("start_level_mm", st["elevation_m"] * 1000.0)) / 1000.0
                steps_out: list[dict[str, Any]] = []
                for tr in f_obj.get("treads") or []:
                    verts_mm = tr.get("vertices_mm") or []
                    if len(verts_mm) < 3:
                        continue
                    poly_xy = [[round(float(v[0]) / 1000.0, 4), round(float(v[1]) / 1000.0, 4)] for v in verts_mm]
                    z_top = round(float(verts_mm[0][2]) / 1000.0, 4)
                    # Continuous waist depth so steps interlock cleanly without floating gaps
                    step_h = round(min(z_top - start_z + 0.08, rise_m + 0.14), 4)
                    z_bot = round(max(start_z - 0.05, z_top - step_h), 4)
                    steps_out.append(
                        {
                            "id": str(tr.get("id") or f"{f_id}-T{len(steps_out) + 1}"),
                            "polygon_m": poly_xy,
                            "z_bottom_m": z_bot,
                            "z_top_m": z_top,
                            "thickness_m": round(max(0.05, z_top - z_bot), 4),
                        }
                    )
                if steps_out:
                    flights_out.append({"id": f"{stair_id}:{f_id}", "name": f_id, "steps": steps_out})

                rail_pts_mm = f_obj.get("outer_rail_centreline_mm") or []
                if len(rail_pts_mm) >= 2:
                    railings_out.append(
                        {
                            "id": f"{stair_id}:{f_id}:rail",
                            "points_m": [
                                [
                                    round(float(p[0]) / 1000.0, 4),
                                    round(float(p[1]) / 1000.0, 4),
                                    round(float(p[2]) / 1000.0, 4),
                                ]
                                for p in rail_pts_mm
                            ],
                            "height_m": 0.90,
                        }
                    )

            for ld in sg.get("landings") or []:
                if str(ld.get("role") or "") != "intermediate":
                    continue
                verts_mm = ld.get("vertices_mm") or []
                if len(verts_mm) < 3:
                    continue
                level_m = round(float(ld.get("level_mm", verts_mm[0][2])) / 1000.0, 4)
                landings_out.append(
                    {
                        "id": f"{stair_id}:{ld.get('id', 'LANDING')}",
                        "name": str(ld.get("id") or "LANDING"),
                        "polygon_m": [[round(float(v[0]) / 1000.0, 4), round(float(v[1]) / 1000.0, 4)] for v in verts_mm],
                        "z_top_m": level_m,
                        "thickness_m": 0.15,
                    }
                )

            void_mm = sg.get("upper_void_vertices_mm") or []
            if len(void_mm) >= 3:
                v_poly = Polygon([(float(p[0]) / 1000.0, float(p[1]) / 1000.0) for p in void_mm])
                if v_poly.is_valid and v_poly.area > 0.05:
                    upper_voids.append((fl_num + 1, v_poly))
        else:
            # Legacy fallback: straight stepped flight inside (x_m, y_m, width_m, length_m)
            sx = float(shaft.get("x_m", 0.0))
            sy = float(shaft.get("y_m", 0.0))
            sw = max(0.80, float(shaft.get("width_m", 1.20)))
            sl = max(1.80, float(shaft.get("length_m", 3.60)))
            n_steps = max(8, round((upper_z - st["elevation_m"]) / 0.185))
            rise = (upper_z - st["elevation_m"]) / n_steps
            along_y = sl >= sw
            run_len = (sl if along_y else sw) / n_steps
            steps_out = []
            for i in range(n_steps):
                z_top = round(st["elevation_m"] + (i + 1) * rise, 4)
                z_bot = round(max(st["elevation_m"], z_top - rise - 0.12), 4)
                if along_y:
                    y0, y1 = sy + i * run_len, sy + (i + 1) * run_len
                    poly_xy = [[round(sx, 4), round(y0, 4)], [round(sx + sw, 4), round(y0, 4)], [round(sx + sw, 4), round(y1, 4)], [round(sx, 4), round(y1, 4)]]
                else:
                    x0, x1 = sx + i * run_len, sx + (i + 1) * run_len
                    poly_xy = [[round(x0, 4), round(sy, 4)], [round(x1, 4), round(sy, 4)], [round(x1, 4), round(sy + sl, 4)], [round(x0, 4), round(sy + sl, 4)]]
                steps_out.append(
                    {
                        "id": f"{stair_id}-T{i + 1}",
                        "polygon_m": poly_xy,
                        "z_bottom_m": z_bot,
                        "z_top_m": z_top,
                        "thickness_m": round(max(0.05, z_top - z_bot), 4),
                    }
                )
            flights_out.append({"id": f"{stair_id}:FLIGHT-1", "name": "FLIGHT-1", "steps": steps_out})
            upper_voids.append((fl_num + 1, box(sx, sy, sx + sw, sy + sl)))

        if flights_out:
            stairs.append(
                {
                    "id": stair_id,
                    "name": f"Stair F{fl_num}-F{fl_num + 1}",
                    "floor_id": st["id"],
                    "floor_number": fl_num,
                    "flights": flights_out,
                    "landings": landings_out,
                    "railings": railings_out,
                }
            )
    return stairs, upper_voids


def _build_gable_closure_walls(
    raw_roof_planes: list[dict[str, Any]],
    compiled_roof_planes: list[dict[str, Any]],
    top_storey: dict[str, Any],
) -> list[dict[str, Any]]:
    """Generate triangular/trapezoidal closure walls under gable and mono-pitch roof verges."""
    gable_walls: list[dict[str, Any]] = []
    for rp_idx, rp in enumerate(raw_roof_planes, start=1):
        solved = (rp.get("properties") or {}).get("solved_geometry") or {}
        family = str(solved.get("roof_family") or "").lower()
        if family not in {"gable", "mono_pitch"}:
            continue
        fp_mm = (solved.get("inputs") or {}).get("footprint_mm") or []
        if len(fp_mm) < 3:
            continue
        eave_z = float(solved.get("eave_elevation_mm", 0.0)) / 1000.0
        fp_m = [(float(p[0]) / 1000.0, float(p[1]) / 1000.0) for p in fp_mm]
        n_pts = len(fp_m)
        ridges_m = [
            [(float(a[0]) / 1000.0, float(a[1]) / 1000.0), (float(b[0]) / 1000.0, float(b[1]) / 1000.0)]
            for a, b in (solved.get("ridges") or [])
        ]

        for edge_idx in range(n_pts):
            p0 = fp_m[edge_idx]
            p1 = fp_m[(edge_idx + 1) % n_pts]
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            elen = math.hypot(dx, dy)
            if elen <= 0.10:
                continue
            ux, uy = dx / elen, dy / elen

            # Sample start, end, midpoint, and any ridge intersection along this edge
            sample_ts = [0.0, elen]
            for r_a, r_b in ridges_m:
                # Project ridge midpoint / endpoints onto edge line
                for rpt in (r_a, r_b):
                    proj = (rpt[0] - p0[0]) * ux + (rpt[1] - p0[1]) * uy
                    if 0.05 < proj < elen - 0.05:
                        sample_ts.append(proj)
            sample_ts.append(elen / 2.0)
            uniq_ts: list[float] = []
            for t in sorted(sample_ts):
                if not uniq_ts or abs(t - uniq_ts[-1]) > 0.02:
                    uniq_ts.append(t)

            top_heights: list[tuple[float, float]] = []
            for t in uniq_ts:
                sx = p0[0] + ux * t
                sy = p0[1] + uy * t
                z_rf = _roof_elevation_at_xy(sx, sy, compiled_roof_planes)
                h_rel = max(0.0, (z_rf - eave_z - 0.015) if z_rf is not None else 0.0)
                top_heights.append((round(t, 4), round(h_rel, 4)))

            max_h = max(h for _, h in top_heights)
            if max_h <= 0.15:
                continue

            # Build closed 2D vertical profile in local (s along edge, z above eave)
            profile_sz: list[list[float]] = [[0.0, 0.0], [round(elen, 4), 0.0]]
            for t, h in reversed(top_heights):
                if h > 0.01 or (t not in (0.0, round(elen, 4))):
                    profile_sz.append([t, h])
            # Remove consecutive duplicates
            dedup_prof: list[list[float]] = []
            for pt in profile_sz:
                if not dedup_prof or math.hypot(pt[0] - dedup_prof[-1][0], pt[1] - dedup_prof[-1][1]) > 0.005:
                    dedup_prof.append(pt)
            if len(dedup_prof) < 3:
                continue

            gable_walls.append(
                {
                    "id": f"gable-{rp_idx}-e{edge_idx + 1}",
                    "name": f"Gable Closure {rp_idx}-{edge_idx + 1}",
                    "floor_id": top_storey["id"],
                    "floor_number": top_storey["floor_number"],
                    "start_m": [round(p0[0], 4), round(p0[1], 4)],
                    "end_m": [round(p1[0], 4), round(p1[1], 4)],
                    "length_m": round(elen, 4),
                    "z_bottom_m": round(eave_z, 4),
                    "thickness_m": 0.15,
                    "profile_sz_m": dedup_prof,
                    "max_height_m": round(max_h, 4),
                }
            )
    return gable_walls


def compile_bim_3d_scene(
    *,
    design_run_id: str,
    project_name: str,
    project_code: str,
    spec_id: str,
    input_snapshot: dict[str, Any],
    civil_calc: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a deterministic 3D architectural + structural scene dict in SI meters."""
    arch = input_snapshot.get("architecture_geometry") or input_snapshot.get("_architecture_geometry_snapshot")
    if not isinstance(arch, dict) or not arch.get("floors"):
        raise ValueError(
            f"DesignRun {design_run_id} has no frozen architecture_geometry snapshot for 3D export."
        )

    floors_raw = sorted(arch.get("floors") or [], key=lambda f: int(f["floor_number"]))
    raw_anc = arch.get("ancillary_geometry")
    anc: dict[str, Any] = raw_anc if isinstance(raw_anc, dict) else {}

    # ── 1. Storeys ────────────────────────────────────────────────────────
    storeys: list[dict[str, Any]] = []
    for idx, fl in enumerate(floors_raw):
        fl_num = int(fl["floor_number"])
        z_m = float(fl.get("level_z_m", (fl_num - 1) * 3.0))
        next_z = (
            float(floors_raw[idx + 1].get("level_z_m", z_m + 3.0))
            if idx + 1 < len(floors_raw)
            else z_m + 3.0
        )
        storeys.append(
            {
                "id": str(fl["id"]),
                "floor_number": fl_num,
                "name": str(fl.get("name") or f"Floor {fl_num}"),
                "elevation_m": round(z_m, 4),
                "storey_height_m": round(max(2.4, next_z - z_m), 4),
                "slab_thickness_m": round(float(fl.get("slab_thickness_m", 0.15)), 4),
            }
        )
    storey_by_id = {s["id"]: s for s in storeys}
    ground_storey = storeys[0]
    top_storey = storeys[-1]

    # ── 2. Structural Grids (prefer Civil V2 multi-bay grids) ─────────────
    raw_grids = anc.get("structural_grids_v2") or anc.get("structural_grids") or []
    grids: list[dict[str, Any]] = [
        {
            "id": str(g["id"]),
            "axis_label": str(g.get("axis_label") or ""),
            "axis_direction": str(g.get("axis_direction") or "X"),
            "position_m": round(float(g.get("position_m", 0.0)), 4),
        }
        for g in raw_grids
        if isinstance(g, dict)
    ]

    # ── 3 & 4. Canonical Non-Overlapping Walls + Correctly Placed Openings ─
    walls, openings = _canonicalize_walls_and_openings(
        raw_walls=list(arch.get("walls") or []),
        raw_openings=list(arch.get("openings") or []),
        storey_by_id=storey_by_id,
        ground_storey=ground_storey,
    )

    # ── 5. 3D Staircases & Upper-Storey Stairwell Void Polygons ───────────
    stairs, upper_stair_voids = _build_stairs_and_voids(
        stair_shafts=list(anc.get("stair_shafts") or []),
        storeys=storeys,
        storey_by_id=storey_by_id,
    )

    # ── 6. Floor Slabs (from floor_plate_source + auto stair void subtraction) ──
    slabs: list[dict[str, Any]] = []
    for fl in floors_raw:
        fid = str(fl["id"])
        st = storey_by_id[fid]
        fps = fl.get("floor_plate_source")
        regions = fps.get("regions", []) if isinstance(fps, dict) else []
        fl_slabs: list[dict[str, Any]] = []
        if regions:
            for r_idx, reg in enumerate(regions, start=1):
                ext = [[round(float(p[0]), 4), round(float(p[1]), 4)] for p in reg.get("exterior_m", [])]
                holes = [
                    [[round(float(p[0]), 4), round(float(p[1]), 4)] for p in ring]
                    for ring in reg.get("holes_m", [])
                ]
                if len(ext) >= 3:
                    fl_slabs.append(
                        {
                            "id": f"slab-F{st['floor_number']}-{r_idx}",
                            "floor_id": fid,
                            "floor_number": st["floor_number"],
                            "name": f"Slab F{st['floor_number']}-{r_idx}",
                            "z_top_m": st["elevation_m"],
                            "thickness_m": st["slab_thickness_m"],
                            "exterior_m": ext,
                            "holes_m": holes,
                        }
                    )
        else:
            pts_x = [w["start_m"][0] for w in walls if w["floor_id"] == fid] + [
                w["end_m"][0] for w in walls if w["floor_id"] == fid
            ]
            pts_y = [w["start_m"][1] for w in walls if w["floor_id"] == fid] + [
                w["end_m"][1] for w in walls if w["floor_id"] == fid
            ]
            if pts_x and pts_y:
                x1, x2, y1, y2 = min(pts_x), max(pts_x), min(pts_y), max(pts_y)
                fl_slabs.append(
                    {
                        "id": f"slab-F{st['floor_number']}-1",
                        "floor_id": fid,
                        "floor_number": st["floor_number"],
                        "name": f"Slab F{st['floor_number']}",
                        "z_top_m": st["elevation_m"],
                        "thickness_m": st["slab_thickness_m"],
                        "exterior_m": [[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
                        "holes_m": [],
                    }
                )

        # Auto-subtract upper stairwell void on floors >= 2
        for void_fl_num, void_poly in upper_stair_voids:
            if void_fl_num == st["floor_number"]:
                next_fl_slabs: list[dict[str, Any]] = []
                for sl_item in fl_slabs:
                    next_fl_slabs.extend(_subtract_void_from_slab(sl_item, void_poly))
                fl_slabs = next_fl_slabs
        slabs.extend(fl_slabs)

    # ── 7. Multi-storey Columns (prefer Civil V2, 1:1 parity preserved) ───
    raw_cols = anc.get("columns_v2") or anc.get("columns") or []
    columns: list[dict[str, Any]] = []
    for col in raw_cols:
        fid = str(col.get("floor_id") or ground_storey["id"])
        st = storey_by_id.get(fid, ground_storey)
        columns.append(
            {
                "id": str(col["id"]),
                "label": str(col.get("column_label") or "C1"),
                "floor_id": st["id"],
                "floor_number": int(col.get("floor_number") or st["floor_number"]),
                "x_m": round(float(col["x_m"]), 4),
                "y_m": round(float(col["y_m"]), 4),
                "z_bottom_m": round(float(col.get("z_bottom_m", st["elevation_m"])), 4),
                "height_m": round(float(col.get("height_m", st["storey_height_m"])), 4),
                "width_m": round(float(col.get("section_width_m", 0.20)), 4),
                "depth_m": round(float(col.get("section_depth_m", 0.20)), 4),
                "grid_ref": str((col.get("properties") or {}).get("grid_ref") or ""),
            }
        )

    # ── 8. Beams (Grade beams + Upper floor beams; prefer Civil V2) ───────
    raw_beams = anc.get("beams_v2") or anc.get("grade_beams") or []
    beams: list[dict[str, Any]] = []
    for b in raw_beams:
        fid = str(b.get("floor_id") or ground_storey["id"])
        st = storey_by_id.get(fid, ground_storey)
        x1, y1 = round(float(b["start_x_m"]), 4), round(float(b["start_y_m"]), 4)
        x2, y2 = round(float(b["end_x_m"]), 4), round(float(b["end_y_m"]), 4)
        length = math.hypot(x2 - x1, y2 - y1)
        if length <= 1e-4:
            continue
        fl_num = int(b.get("floor_number") or st["floor_number"])
        top_z = round(
            float(
                b.get(
                    "top_z_m",
                    st["elevation_m"] - st["slab_thickness_m"] if fl_num == 1 else st["elevation_m"],
                )
            ),
            4,
        )
        beams.append(
            {
                "id": str(b["id"]),
                "code": str(b.get("beam_code") or f"B-{len(beams) + 1:02d}"),
                "floor_id": st["id"],
                "floor_number": fl_num,
                "start_m": [x1, y1],
                "end_m": [x2, y2],
                "length_m": round(length, 4),
                "width_m": round(float(b.get("width_m", 0.20)), 4),
                "depth_m": round(float(b.get("depth_m", 0.40)), 4),
                "top_z_m": top_z,
            }
        )

    # ── 9. Foundations (Isolated / Combined / Pile Cap + Piles) ───────────
    civil_v2 = (civil_calc or {}).get("civil_v2") if isinstance(civil_calc, dict) else None
    raw_fnds_v2 = anc.get("foundations_v2")
    raw_fnds = raw_fnds_v2 or anc.get("footings") or []
    calculated_pads = {
        str(pad["footing_code"]): pad for pad in (civil_v2.get("foundations") or [])
    } if raw_fnds_v2 and isinstance(civil_v2, dict) else {}
    foundations: list[dict[str, Any]] = []
    piles: list[dict[str, Any]] = []
    for f_idx, fnd in enumerate(raw_fnds, start=1):
        w_m = round(float(fnd.get("width_m", 1.20)), 4)
        l_m = round(float(fnd.get("length_m", w_m)), 4)
        d_m = round(float(fnd.get("depth_m", 0.35)), 4)
        cx = round(float(fnd.get("center_x_m", float(fnd.get("x_m", 0.0)) + w_m / 2.0)), 4)
        cy = round(float(fnd.get("center_y_m", float(fnd.get("y_m", 0.0)) + l_m / 2.0)), 4)
        code = str(fnd.get("footing_code") or fnd.get("footing_type_code") or f"F{f_idx}")
        ftype = str(fnd.get("foundation_type") or fnd.get("footing_type") or "isolated")
        top_z = round(
            float(fnd.get("top_z_m", ground_storey["elevation_m"] - ground_storey["slab_thickness_m"] - 0.50)),
            4,
        )
        actions_kn = {}
        if raw_fnds_v2:
            calculated = calculated_pads.get(code, fnd)
            for key in ("service_p_kn", "factored_pu_kn"):
                value = calculated.get(key)
                if value is None:
                    continue
                if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
                    raise ValueError(f"Civil V2 footing {code} has invalid {key}.")
                if fnd.get(key) is not None and fnd[key] != value:
                    raise ValueError(f"Civil V2 footing {code} has inconsistent {key}.")
                actions_kn[key] = value

        foundations.append(
            {
                "id": str(fnd.get("id") or f"fnd-{code}"),
                "code": code,
                "foundation_type": ftype,
                "center_m": [cx, cy],
                "width_m": w_m,
                "length_m": l_m,
                "depth_m": d_m,
                "top_z_m": top_z,
                **({"actions_kn": actions_kn} if actions_kn else {}),
                **({"long_axis": fnd["long_axis"], "column_coords_m": fnd["column_coords_m"]}
                   if fnd.get("long_axis") and fnd.get("column_coords_m") else {}),
            }
        )
        if ftype == "pile_cap":
            pile_dia_m = round(float(fnd.get("pile_diameter_mm", 220.0)) / 1000.0, 4)
            pile_shape_kind = str(fnd.get("pile_type") or fnd.get("pile_shape") or "driven").lower()
            is_bored = "bore" in pile_shape_kind or "circ" in pile_shape_kind or "round" in pile_shape_kind
            source_length = fnd.get("pile_length_m") if raw_fnds_v2 else None
            if source_length is not None and (
                not isinstance(source_length, (int, float)) or isinstance(source_length, bool)
                or not math.isfinite(source_length) or source_length <= 0
            ):
                raise ValueError(f"Civil V2 footing {code} has invalid pile_length_m.")
            for p_i, (px, py) in enumerate(fnd.get("pile_coordinates_local_m") or [[0.0, 0.0]], start=1):
                piles.append(
                    {
                        "id": f"pile-{code}-{p_i}",
                        "cap_code": code,
                        "x_m": round(cx + float(px), 4),
                        "y_m": round(cy + float(py), 4),
                        "top_z_m": round(top_z - d_m + 0.10, 4),
                        "length_m": float(source_length) if source_length is not None else 6.0,
                        **({"length_requires_geotechnical_input": True}
                           if raw_fnds_v2 and source_length is None else {}),
                        "diameter_m": pile_dia_m,
                        "shape": "circular" if is_bored else "square",
                    }
                )

    # ── 10. Pedestals (connect every Floor-1 column to its matching footing) ──
    pedestals: list[dict[str, Any]] = []
    min_fl_num = ground_storey["floor_number"]
    for col in columns:
        if col["floor_number"] != min_fl_num or not foundations:
            continue
        cx_c, cy_c = col["x_m"], col["y_m"]
        matched_fnd: dict[str, Any] | None = next((
            fnd for fnd in foundations if any(
                abs(float(x) - cx_c) <= 0.0001 and abs(float(y) - cy_c) <= 0.0001
                for x, y in fnd.get("column_coords_m", ())
            )
        ), None)
        for fnd in foundations:
            if matched_fnd is not None:
                break
            if fnd.get("column_coords_m"):
                continue
            fcx, fcy = fnd["center_m"]
            if (
                abs(cx_c - fcx) <= fnd["width_m"] / 2.0 + 0.08
                and abs(cy_c - fcy) <= fnd["length_m"] / 2.0 + 0.08
            ):
                matched_fnd = fnd
                break
        legacy_candidates = [fnd for fnd in foundations if not fnd.get("column_coords_m")]
        if matched_fnd is None and legacy_candidates:
            nearest = min(legacy_candidates, key=lambda f: math.hypot(cx_c - f["center_m"][0], cy_c - f["center_m"][1]))
            if math.hypot(cx_c - nearest["center_m"][0], cy_c - nearest["center_m"][1]) <= 1.25:
                matched_fnd = nearest
        if matched_fnd is not None and col["z_bottom_m"] - matched_fnd["top_z_m"] > 0.01:
            ped_h = round(col["z_bottom_m"] - matched_fnd["top_z_m"], 4)
            ped_w = round(max(col["width_m"], 0.25), 4)
            ped_d = round(max(col["depth_m"], 0.25), 4)
            ped_tag = col["grid_ref"] or col["label"]
            pedestals.append(
                {
                    "id": f"ped-{col['id']}",
                    "label": f"PED-{ped_tag}",
                    "floor_id": ground_storey["id"],
                    "floor_number": min_fl_num,
                    "footing_code": matched_fnd["code"],
                    "x_m": cx_c,
                    "y_m": cy_c,
                    "z_bottom_m": matched_fnd["top_z_m"],
                    "z_top_m": col["z_bottom_m"],
                    "height_m": ped_h,
                    "width_m": ped_w,
                    "depth_m": ped_d,
                }
            )

    # ── 11. Roof Planes & Ridge/Hip Cap Members ───────────────────────────
    top_col_tops = [c["z_bottom_m"] + c["height_m"] for c in columns if c["floor_number"] == top_storey["floor_number"]]
    default_roof_z = round(max(top_col_tops) if top_col_tops else top_storey["elevation_m"] + 2.80, 4)
    raw_roof_planes = list(anc.get("roof_planes") or [])
    roof_planes: list[dict[str, Any]] = []
    roof_ridges: list[dict[str, Any]] = []
    for rp_idx, rp in enumerate(raw_roof_planes, start=1):
        solved = (rp.get("properties") or {}).get("solved_geometry") or {}
        faces = solved.get("faces") or []
        if faces:
            if (solved.get("units") or {}).get("coordinates") != "mm":
                raise ValueError("Lapin export requires roof-face coordinates in millimetres.")
            for face in faces:
                points = [[float(value) / 1000.0 for value in point] for point in face["vertices_mm"]]
                roof_planes.append(
                    {
                        "id": f"{rp['id']}:{face['id']}",
                        "name": f"Roof {rp_idx} face {face['id']}",
                        "roof_family": str(solved.get("roof_family") or "gable"),
                        "eave_z_m": min(point[2] for point in points),
                        "pitch_deg": round(float(rp["slope_deg"]), 2),
                        "thickness_m": 0.12,
                        "polygon_m": [point[:2] for point in points],
                        "vertices_wcs_m": points,
                        "normal": face["normal"],
                        "source_status": solved.get("source_status", "derived_preliminary"),
                    }
                )
            for r_kind, raw_edges in (("ridge", solved.get("ridges") or []), ("hip", solved.get("hips") or [])):
                for e_i, edge in enumerate(raw_edges, start=1):
                    if len(edge) != 2:
                        continue
                    p0 = [round(float(v) / 1000.0, 4) for v in edge[0]]
                    p1 = [round(float(v) / 1000.0, 4) for v in edge[1]]
                    if math.dist(p0, p1) > 0.05:
                        roof_ridges.append(
                            {
                                "id": f"roof-{rp_idx}-{r_kind}-{e_i}",
                                "name": f"Roof {r_kind.title()} {e_i}",
                                "kind": r_kind,
                                "floor_id": top_storey["id"],
                                "start_m": p0,
                                "end_m": p1,
                                "width_m": 0.14,
                                "depth_m": 0.16,
                            }
                        )
            continue
        verts = rp.get("boundary_vertices") or []
        poly = [[round(float(v["x_m"]), 4), round(float(v["y_m"]), 4)] for v in verts if "x_m" in v]
        if len(poly) >= 3:
            roof_planes.append(
                {
                    "id": str(rp.get("id") or f"roof-{rp_idx}"),
                    "name": f"Roof Plane {rp_idx}",
                    "roof_family": "flat",
                    "eave_z_m": round(float(rp.get("eave_elevation_m", default_roof_z)), 4),
                    "pitch_deg": round(float(rp.get("slope_deg", 0.0)), 2),
                    "thickness_m": 0.15,
                    "polygon_m": poly,
                    "source_status": "preliminary_envelope",
                }
            )

    if not roof_planes and slabs:
        top_slab = max(slabs, key=lambda s: s["floor_number"])
        xs = [p[0] for p in top_slab["exterior_m"]]
        ys = [p[1] for p in top_slab["exterior_m"]]
        ov = 0.60
        roof_planes.append(
            {
                "id": "roof-envelope-1",
                "name": "Preliminary Roof Envelope",
                "roof_family": "flat",
                "eave_z_m": default_roof_z,
                "pitch_deg": 0.0,
                "thickness_m": 0.15,
                "source_status": "preliminary_envelope",
                "polygon_m": [
                    [round(min(xs) - ov, 4), round(min(ys) - ov, 4)],
                    [round(max(xs) + ov, 4), round(min(ys) - ov, 4)],
                    [round(max(xs) + ov, 4), round(max(ys) + ov, 4)],
                    [round(min(xs) - ov, 4), round(max(ys) + ov, 4)],
                ],
            }
        )

    eave_z_m = round(min(float(rp["eave_z_m"]) for rp in roof_planes) if roof_planes else default_roof_z, 4)

    # ── 12. Top-Storey Roof Tie Beams (RB-*) & King Posts (KP-*) ──────────
    roof_tie_beams: list[dict[str, Any]] = []
    top_fl_beams = [b for b in beams if b["floor_number"] == top_storey["floor_number"]]
    for rb_idx, bm in enumerate(top_fl_beams, start=1):
        roof_tie_beams.append(
            {
                "id": f"rb-{bm['id']}",
                "code": f"RB-{rb_idx:02d}",
                "floor_id": top_storey["id"],
                "floor_number": top_storey["floor_number"],
                "start_m": bm["start_m"],
                "end_m": bm["end_m"],
                "length_m": bm["length_m"],
                "width_m": 0.15,
                "depth_m": 0.30,
                "top_z_m": eave_z_m,
                "source_status": "derived_preliminary_roof_tie",
            }
        )

    king_posts: list[dict[str, Any]] = []
    for col in columns:
        if col["floor_number"] != top_storey["floor_number"]:
            continue
        col_top = round(col["z_bottom_m"] + col["height_m"], 4)
        z_roof = _roof_elevation_at_xy(col["x_m"], col["y_m"], roof_planes)
        if z_roof is not None and z_roof - col_top > 0.12:
            kp_h = round(z_roof - col_top - 0.015, 4)
            kp_tag = col["grid_ref"] or col["label"]
            king_posts.append(
                {
                    "id": f"kp-{col['id']}",
                    "label": f"KP-{kp_tag}",
                    "floor_id": top_storey["id"],
                    "floor_number": top_storey["floor_number"],
                    "x_m": col["x_m"],
                    "y_m": col["y_m"],
                    "z_bottom_m": col_top,
                    "z_top_m": round(col_top + kp_h, 4),
                    "height_m": kp_h,
                    "width_m": col["width_m"],
                    "depth_m": col["depth_m"],
                }
            )

    # ── 13. Gable / Mono-Pitch End Closure Walls ──────────────────────────
    gable_walls = _build_gable_closure_walls(raw_roof_planes, roof_planes, top_storey)

    # ── 14. Top-Storey Ceiling Coverings (IfcCovering .CEILING.) ──────────
    ceilings: list[dict[str, Any]] = []
    for sl in slabs:
        if sl["floor_number"] == top_storey["floor_number"]:
            ceilings.append(
                {
                    "id": f"ceil-{sl['id']}",
                    "name": f"Ceiling F{top_storey['floor_number']}",
                    "floor_id": top_storey["id"],
                    "floor_number": top_storey["floor_number"],
                    "z_top_m": round(eave_z_m - 0.02, 4),
                    "thickness_m": 0.02,
                    "exterior_m": sl["exterior_m"],
                    "holes_m": sl.get("holes_m") or [],
                }
            )

    # ── 15. Room Volumes (IfcSpace with Thai/English labels & area) ───────
    boundaries_by_room: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for bnd in arch.get("boundaries") or []:
        boundaries_by_room[str(bnd.get("room_id") or "")].append(bnd)

    spaces: list[dict[str, Any]] = []
    for rm in arch.get("rooms") or []:
        rid = str(rm.get("id") or "")
        bnds = sorted(boundaries_by_room.get(rid, []), key=lambda b: int(b.get("vertex_order", 0)))
        if len(bnds) < 3:
            continue
        poly_xy = [[round(float(b["x_m"]), 4), round(float(b["y_m"]), 4)] for b in bnds]
        fid = str(rm.get("floor_id") or ground_storey["id"])
        st = storey_by_id.get(fid, ground_storey)
        room_code = str(rm.get("room_code") or rm.get("code") or rid[:8])
        room_name = str(rm.get("name") or room_code)
        area_sqm = round(float(rm.get("area_sqm", Polygon(poly_xy).area)), 3)
        spaces.append(
            {
                "id": f"space-{rid}",
                "room_id": rid,
                "floor_id": st["id"],
                "floor_number": st["floor_number"],
                "code": room_code,
                "name": room_name,
                "room_type": str(rm.get("room_type") or "room"),
                "area_sqm": area_sqm,
                "z_bottom_m": st["elevation_m"],
                "height_m": round(min(2.70, max(2.20, st["storey_height_m"] - st["slab_thickness_m"] - 0.05)), 4),
                "polygon_m": poly_xy,
            }
        )

    # ── 16. Site Ground Pad (IfcSite parcel slab at Z = -0.15 m) ──────────
    site_verts_raw = anc.get("site_boundary_vertices") or []
    site_poly: list[list[float]] = []
    if len(site_verts_raw) >= 3:
        ordered_sv = sorted(site_verts_raw, key=lambda v: int(v.get("vertex_order", 0)))
        site_poly = [[round(float(v["x_m"]), 4), round(float(v["y_m"]), 4)] for v in ordered_sv if "x_m" in v]
    if len(site_poly) < 3:
        all_xs = [w["start_m"][0] for w in walls] + [w["end_m"][0] for w in walls] + [c["x_m"] for c in columns]
        all_ys = [w["start_m"][1] for w in walls] + [w["end_m"][1] for w in walls] + [c["y_m"] for c in columns]
        if all_xs and all_ys:
            pad_m = 2.5
            site_poly = [
                [round(min(all_xs) - pad_m, 4), round(min(all_ys) - pad_m, 4)],
                [round(max(all_xs) + pad_m, 4), round(min(all_ys) - pad_m, 4)],
                [round(max(all_xs) + pad_m, 4), round(max(all_ys) + pad_m, 4)],
                [round(min(all_xs) - pad_m, 4), round(max(all_ys) + pad_m, 4)],
            ]

    site_pad: dict[str, Any] | None = (
        {
            "id": "site-ground-pad",
            "name": "Site Ground Pad",
            "z_top_m": round(ground_storey["elevation_m"] - ground_storey["slab_thickness_m"], 4),
            "thickness_m": 0.05,
            "polygon_m": site_poly,
        }
        if len(site_poly) >= 3
        else None
    )

    civil_takeoff = civil_v2.get("rebar_takeoff") if isinstance(civil_v2, dict) else None
    takeoff_summary = {}
    if isinstance(civil_takeoff, dict) and civil_takeoff.get("schema") == "scaffold.civil_v2_rebar_takeoff/1":
        summary = civil_takeoff.get("summary")
        if not isinstance(summary, dict):
            raise ValueError("Civil V2 takeoff summary is missing.")
        for field in ("total_net_concrete_m3", "total_rebar_kg", "total_formwork_m2"):
            value = summary.get(field)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value < 0:
                raise ValueError(f"Civil V2 takeoff has invalid {field}.")
            takeoff_summary[field] = value

    return {
        "schema": "scaffold.bim_3d_scene/1",
        "units": "m",
        "coordinate_system": "right_handed_wcs_matching_dxf",
        "lineage": {
            "design_run_id": design_run_id,
            "spec_id": spec_id,
            "project_name": project_name,
            "project_code": project_code,
            "civil_method_version": (
                str(civil_v2.get("method_version"))
                if isinstance(civil_v2, dict)
                else str(input_snapshot.get("civil_method_version") or "V1")
            ),
        },
        "storeys": storeys,
        "grids": grids,
        "walls": walls,
        "openings": openings,
        "slabs": slabs,
        "columns": columns,
        "pedestals": pedestals,
        "beams": beams,
        "roof_tie_beams": roof_tie_beams,
        "king_posts": king_posts,
        "foundations": foundations,
        "piles": piles,
        "roof_planes": roof_planes,
        "roof_ridges": roof_ridges,
        "gable_walls": gable_walls,
        "stairs": stairs,
        "ceilings": ceilings,
        "spaces": spaces,
        "site_pad": site_pad,
        **({"civil_takeoff_summary": takeoff_summary} if takeoff_summary else {}),
    }
