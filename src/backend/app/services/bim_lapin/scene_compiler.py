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
- Source-bound room ceilings, room `IfcSpace` volumes, and `IfcSite` parcel ground pad
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from app.services.bim_lapin.pipe_axis_review import screen_pipe_axes
from app.services.bim_lapin.sanitary_coordination import sanitary_coordination
from app.services.calculators.civil_v2.pile_type import pile_type
from app.services.calculators.eave_board import eave_board, follows_design
from app.services.calculators.entry_porch import entry_light, entry_recess
from app.services.calculators.entry_stair import PAVING_M, TREAD_M, entry_flight, read_basis
from app.services.calculators.foundation_source import foundation_top_level_m, pedestal_size_m
from app.services.calculators.opening_detail import lintel_members
from app.services.calculators.roof_beam_boxes import roof_beam_bodies
from app.services.calculators.roof_structure import KEY as ROOF_STRUCTURE
from app.services.house_traits import has_template, house_style
from app.services.sanitary_fixture_bodies import read_layout
from app.services.generators.arch_furniture_layout import (
    build_room_furniture_layout,
    furniture_opening_clearance,
    opening_approach_zone,
)
from app.services.generators.ceiling_finish_model import (
    bind_spec_ceiling_finishes,
    finish_parts,
    validate_beam_drops,
    read_ceiling_finish,
)
from shapely import get_coordinates, get_parts, union_all
from shapely.affinity import affine_transform
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box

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
        "carport_open_side",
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
    *, untyped_wall: str = "wall_brick_100",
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
            "wall_type_code": str(w.get("wall_type_code") or untyped_wall),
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
                "number": op.get("opening_number"),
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
        swing_side = po["swing_side"]
        swing_direction = po["swing_direction"]
        if host is not None:
            sx, sy = host["start_m"]
            ux, uy = host["_ux"], host["_uy"]
            if po["raw_dir"] is not None:
                raw_ux, raw_uy = po["raw_dir"]
                if raw_ux * ux + raw_uy * uy < 0:
                    swing_side = {"left": "right", "right": "left"}.get(swing_side, swing_side)
                    swing_direction = {"in": "out", "out": "in", "inward": "outward", "outward": "inward"}.get(
                        swing_direction, swing_direction,
                    )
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
                "swing_side": swing_side,
                "swing_direction": swing_direction,
                "code": po["code"],
                # The number printed on A-11, A-24, the elevations and the schedules, such as D203
                **({"number": po["number"]} if po["number"] else {}),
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


def _verge_boards(
    strips: Any, faces: list[dict[str, Any]], drop_m: float, plane_number: int, floor_id: str,
) -> list[dict[str, Any]]:
    """Boards under the sloped roof ends, one per roof face, at the same drop as the flat eave board.

    A closed verge is an assumption until the owner confirms it. Plan areas add up to the billed flat area.
    """
    boards: list[dict[str, Any]] = []
    for face in faces:
        nx, ny, nz = (float(v) for v in face["normal"])
        x0, y0, z0 = (float(v) / 1000 for v in face["vertices_mm"][0])
        part = strips.intersection(Polygon([(p[0] / 1000, p[1] / 1000) for p in face["vertices_mm"]]))
        for piece in getattr(part, "geoms", [part]):
            if not isinstance(piece, Polygon) or piece.area <= 0.05:
                continue
            surface = [[round(x, 4), round(y, 4), round(z0 - (nx * (x - x0) + ny * (y - y0)) / nz - drop_m, 4)]
                       for x, y in piece.exterior.coords[:-1]]
            boards.append({
                "id": f"soffit-verge-{plane_number}-{len(boards) + 1}",
                "name": f"Roof Verge Soffit {plane_number}-{len(boards) + 1}",
                "description": "ASSUMED closed verge soffit. Owner to confirm.",
                "floor_id": floor_id,
                "z_bottom_m": min(p[2] for p in surface),
                "thickness_m": 0.025,
                "exterior_m": [p[:2] for p in surface],
                "holes_m": [],
                "vertices_wcs_m": surface,
                "normal": [nx, ny, nz],
            })
    return boards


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


def _clip_stair_waist(waist: dict[str, Any], column_footprints: Any) -> list[dict[str, Any]]:
    """Cut vertical column pockets out of the sawtooth waist by extruding its remaining bands."""
    ox, oy, oz = waist["origin_m"]
    ux, uy = waist["run_dir_xy"]
    width = waist["width_m"]
    profile = Polygon(waist["profile_sz_m"])
    start, bottom, end, top = profile.bounds
    # Local plan coordinates follow the run and the direction of extrusion.
    obstruction = affine_transform(
        column_footprints, [ux, uy, uy, -ux, -ux * ox - uy * oy, -uy * ox + ux * oy],
    ).intersection(box(start, 0, end, width))
    if obstruction.area <= 1e-8:
        return [waist]

    breaks = sorted({0.0, width, *(round(float(t), 6) for _, t in get_coordinates(obstruction))})
    segments = []
    for t0, t1 in zip(breaks, breaks[1:]):
        if t1 - t0 <= 1e-6:
            continue
        middle = (t0 + t1) / 2
        available = LineString([(start, middle), (end, middle)]).difference(obstruction)
        for span in get_parts(available):
            if span.geom_type != "LineString" or span.length <= 1e-6:
                continue
            s0, _, s1, _ = span.bounds
            for part in get_parts(profile.intersection(box(s0, bottom, s1, top))):
                if part.geom_type == "Polygon" and part.area > 1e-8:
                    segments.append({
                        **waist,
                        "origin_m": [round(ox + uy * t0, 6), round(oy - ux * t0, 6), oz],
                        "width_m": round(t1 - t0, 6),
                        "profile_sz_m": [[round(s, 6), round(z, 6)] for s, z in list(part.exterior.coords)[:-1]],
                    })
    return segments


def _build_stairs_and_voids(
    stair_shafts: list[dict[str, Any]],
    storeys: list[dict[str, Any]],
    storey_by_id: dict[str, dict[str, Any]],
    rail_bars: dict[str, int] | None = None,
    structures: dict[str, dict[str, Any]] | None = None,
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
        access_regions: list[dict[str, Any]] = []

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
                    # Continuous waist depth sitting on top of start_z (never dip below FFL into pedestals)
                    step_h = round(min(z_top - start_z + 0.08, rise_m + 0.14), 4)
                    z_bot = round(max(start_z, z_top - step_h), 4)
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
                    # Compute continuous sawtooth RC waist profile + warm oak tread caps (P3-01)
                    waist_obj: dict[str, Any] | None = None
                    tread_caps: list[dict[str, Any]] = []
                    if len(steps_out) >= 2:
                        c0_x = sum(p[0] for p in steps_out[0]["polygon_m"]) / len(steps_out[0]["polygon_m"])
                        c0_y = sum(p[1] for p in steps_out[0]["polygon_m"]) / len(steps_out[0]["polygon_m"])
                        c1_x = sum(p[0] for p in steps_out[-1]["polygon_m"]) / len(steps_out[-1]["polygon_m"])
                        c1_y = sum(p[1] for p in steps_out[-1]["polygon_m"]) / len(steps_out[-1]["polygon_m"])
                        rdx, rdy = c1_x - c0_x, c1_y - c0_y
                        rlen_c = math.hypot(rdx, rdy)
                        if rlen_c > 0.05:
                            rux, ruy = rdx / rlen_c, rdy / rlen_c
                            # Perpendicular width axis (-ruy, rux)
                            pux, puy = -ruy, rux
                            all_pts = [pt for stp in steps_out for pt in stp["polygon_m"]]
                            s_all = [pt[0] * rux + pt[1] * ruy for pt in all_pts]
                            w_all = [pt[0] * pux + pt[1] * puy for pt in all_pts]
                            s_min, s_max = min(s_all), max(s_all)
                            w_min, w_max = min(w_all), max(w_all)
                            flight_w = w_max - w_min
                            if flight_w > 0.20 and (s_max - s_min) > 0.20:
                                # Build sawtooth top profile in local (s from s_min, z from start_z)
                                tread_t = 0.025
                                waist_t = float((structures or {}).get(stair_id, {}).get("waist_mm") or 140) / 1000
                                saw_pts: list[list[float]] = []
                                ordered_steps = sorted(
                                    steps_out,
                                    key=lambda stp: sum(p[0] * rux + p[1] * ruy for p in stp["polygon_m"]) / len(stp["polygon_m"]),
                                )
                                prev_s_hi = 0.0
                                for stp_i, stp in enumerate(ordered_steps):
                                    st_s = [p[0] * rux + p[1] * ruy - s_min for p in stp["polygon_m"]]
                                    s_lo_i = max(0.0, min(st_s))
                                    s_hi_i = max(s_lo_i + 0.05, max(st_s))
                                    z_rc_top = max(0.02, stp["z_top_m"] - tread_t - start_z)
                                    if stp_i == 0:
                                        saw_pts.append([round(s_lo_i, 4), 0.0])
                                        saw_pts.append([round(s_lo_i, 4), round(z_rc_top, 4)])
                                    else:
                                        saw_pts.append([round(prev_s_hi, 4), round(z_rc_top, 4)])
                                    saw_pts.append([round(s_hi_i, 4), round(z_rc_top, 4)])
                                    prev_s_hi = s_hi_i
                                    # Build oak tread cap with 20 mm front nosing overhang
                                    nosing = 0.020
                                    cap_s0 = max(0.0, s_lo_i - nosing)
                                    cap_s1 = s_hi_i
                                    cap_poly = [
                                        [
                                            round((s_min + cs) * rux + cw * pux, 4),
                                            round((s_min + cs) * ruy + cw * puy, 4),
                                        ]
                                        for cs, cw in (
                                            (cap_s0, w_min),
                                            (cap_s1, w_min),
                                            (cap_s1, w_max),
                                            (cap_s0, w_max),
                                        )
                                    ]
                                    tread_caps.append(
                                        {
                                            "id": f"{stp['id']}-cap",
                                            "polygon_m": cap_poly,
                                            "z_bottom_m": round(stp["z_top_m"] - tread_t, 4),
                                            "z_top_m": stp["z_top_m"],
                                            "thickness_m": tread_t,
                                        }
                                    )
                                # Smooth sloped soffit underside clamped at z >= 0 (never dips below start_z!)
                                top_rc_z = saw_pts[-1][1]
                                soffit_end_z = max(0.0, top_rc_z - waist_t - rise_m * 0.5)
                                saw_pts.append([round(prev_s_hi, 4), round(soffit_end_z, 4)])
                                # Foot of diagonal soffit meeting start_z cleanly
                                run_total = max(0.10, prev_s_hi)
                                rise_total = max(0.10, top_rc_z)
                                soffit_foot_s = min(run_total * 0.35, waist_t * run_total / rise_total)
                                if soffit_foot_s > 0.02:
                                    saw_pts.append([round(soffit_foot_s, 4), 0.0])
                                # Origin at (s_min, w_max) so extrude along +Z_local = (ruy, -rux, 0) = -p_axis covers [w_min, w_max]!
                                orig_x = round(s_min * rux + w_max * pux, 4)
                                orig_y = round(s_min * ruy + w_max * puy, 4)
                                waist_obj = {
                                    "origin_m": [orig_x, orig_y, round(start_z, 4)],
                                    "run_dir_xy": [round(rux, 6), round(ruy, 6)],
                                    "width_m": round(flight_w, 4),
                                    "profile_sz_m": saw_pts,
                                }
                    flights_out.append(
                        {
                            "id": f"{stair_id}:{f_id}",
                            "name": f_id,
                            "steps": steps_out,
                            "riser_count": int(f_obj.get("riser_count", len(steps_out) + 1)),
                            "rise_m": rise_m,
                            "going_m": float(sg.get("net_going_mm", 260.0)) / 1000,
                            **({"waist": waist_obj} if waist_obj is not None else {}),
                            **({"tread_caps": tread_caps} if tread_caps else {}),
                        }
                    )

                for rail_field, suffix in (("outer_rail_centreline_mm", "rail"),
                                           ("inner_rail_centreline_mm", "rail-inner")):
                    rail_pts_mm = f_obj.get(rail_field) or []
                    if len(rail_pts_mm) < 2:
                        continue
                    railings_out.append(
                        {
                            "id": f"{stair_id}:{f_id}:{suffix}",
                            "points_m": [
                                [
                                    round(float(p[0]) / 1000.0, 4),
                                    round(float(p[1]) / 1000.0, 4),
                                    round(float(p[2]) / 1000.0, 4),
                                ]
                                for p in rail_pts_mm
                            ],
                            "height_m": float((sg.get("profile") or {}).get(
                                "rail_centreline_height_mm", 900.)) / 1000.,
                            "seated": bool((sg.get("profile") or {}).get("guard_post_setback_mm")),
                            **({"bars_between": rail_bars[stair_id]} if rail_bars and stair_id in rail_bars else {}),
                        }
                    )

            for ld in sg.get("landings") or []:
                verts_mm = ld.get("vertices_mm") or []
                if len(verts_mm) < 3:
                    continue
                level_m = round(float(ld.get("level_mm", verts_mm[0][2])) / 1000.0, 4)
                polygon_m = [[round(float(v[0]) / 1000.0, 4), round(float(v[1]) / 1000.0, 4)] for v in verts_mm]
                if ld.get("role") == "floor_access" and (sg.get("profile") or {}).get("guard_post_setback_mm"):
                    access_regions.append({"polygon_m": polygon_m, "z_top_m": level_m})
                if ld.get("role") != "intermediate":
                    continue
                landings_out.append(
                    {
                        "id": f"{stair_id}:{ld.get('id', 'LANDING')}",
                        "name": str(ld.get("id") or "LANDING"),
                        "polygon_m": polygon_m,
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
            flights_out.append({
                "id": f"{stair_id}:FLIGHT-1", "name": "FLIGHT-1", "steps": steps_out,
                "riser_count": n_steps, "rise_m": rise, "going_m": run_len,
            })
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
                    **({"access_regions": access_regions} if access_regions else {}),
                }
            )
    return stairs, upper_voids


def build_gable_closure_walls(
    raw_roof_planes: list[dict[str, Any]],
    compiled_roof_planes: list[dict[str, Any]],
    storey_by_id: dict[str, dict[str, Any]],
    top_storey: dict[str, Any],
) -> list[dict[str, Any]]:
    """Generate triangular/trapezoidal closure walls under gable and mono-pitch roof verges."""
    gable_walls: list[dict[str, Any]] = []
    for rp_idx, rp in enumerate(raw_roof_planes, start=1):
        rp_props = rp.get("properties") or {}
        solved = rp_props.get("solved_geometry") or {}
        family = str(solved.get("roof_family") or "").lower()
        if family not in {"gable", "mono_pitch"}:
            continue
        if rp_props.get("open_sided_canopy") is True:
            continue
        ov_mm = float((solved.get("inputs") or {}).get("overhang_mm") or 0.0)
        if (
            rp_props.get("parapet") is True
            or str(rp_props.get("roof_style") or "").lower() in {"modern_parapet", "parapet", "hidden_roof"}
            or (family == "mono_pitch" and ov_mm <= 50.0 and str(rp.get("plane_label") or "").upper() != "R2-CARPORT")
        ):
            # Modern parapet roof is enclosed by perimeter parapet_walls; skip gable closure to prevent wall clash
            continue
        fp_mm = (solved.get("inputs") or {}).get("footprint_mm") or []
        if len(fp_mm) < 3:
            continue
        eave_z = float(solved.get("eave_elevation_mm", 0.0)) / 1000.0
        datum = (rp_props.get("input_provenance") or {}).get("eave_elevation_mm") or {}
        wall_top_mm = datum.get("wall_top_mm")
        closure_base_z = float(wall_top_mm) / 1000.0 if wall_top_mm is not None else eave_z
        plane_id = str(rp.get("id") or f"roof-{rp_idx}")
        faces = [face for face in compiled_roof_planes if face.get("plane_id") == plane_id]
        storey = storey_by_id.get(str(rp.get("floor_id")), top_storey)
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
                z_rf = _roof_elevation_at_xy(sx, sy, faces)
                h_rel = max(0.0, (z_rf - closure_base_z) if z_rf is not None else 0.0)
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
                    "floor_id": storey["id"],
                    "floor_number": storey["floor_number"],
                    "start_m": [round(p0[0], 4), round(p0[1], 4)],
                    "end_m": [round(p1[0], 4), round(p1[1], 4)],
                    "length_m": round(elen, 4),
                    "z_bottom_m": round(closure_base_z, 4),
                    "thickness_m": 0.15,
                    "profile_sz_m": dedup_prof,
                    "max_height_m": round(max_h, 4),
                }
            )
    return gable_walls


def _compile_room_ceilings(
    snapshot: dict[str, Any],
    rooms: list[dict[str, Any]],
    boundaries_by_room: dict[str, list[dict[str, Any]]],
    storeys: list[dict[str, Any]],
    spec_id: str,
) -> list[dict[str, Any]] | None:
    architecture = snapshot.get("architecture")
    if not isinstance(architecture, dict) or "ceiling_finishes" not in architecture:
        return None
    rooms_by_floor: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for room in rooms:
        rooms_by_floor[str(room.get("floor_id"))].append(dict(room))
    floors = [{"floor_id": st["id"], "rooms": rooms_by_floor[st["id"]]} for st in storeys]
    bind_spec_ceiling_finishes(floors, snapshot, spec_id=spec_id)

    def to_metres(points: Iterable[tuple[float, float]]) -> list[list[float]]:
        return [[x / 1000, y / 1000] for x, y in list(points)[:-1]]

    ceilings: list[dict[str, Any]] = []
    # The board of the selected ceiling system, by finish and material. A Run without that record keeps the
    # earlier drawing thickness. The specified height anchors the underside in both cases.
    boards = {(str(row.get("finish_id")), row.get("catalog_code")): (row.get("catalog_source") or {}).get("board_thickness_mm")
              for row in snapshot.get("preliminary_ceiling_parameter_register") or []}
    display_thickness_m = 0.02
    for storey in storeys:
        for room in sorted(rooms_by_floor[storey["id"]], key=lambda row: str(row["id"])):
            finish = read_ceiling_finish(room, storey["id"], spec_id=spec_id)
            if finish is None:
                continue
            vertices = sorted(boundaries_by_room[finish.room_id], key=lambda vertex: int(vertex["vertex_order"]))
            points = [(float(row["x_m"]) * 1000, float(row["y_m"]) * 1000) for row in vertices]
            if finish.drops:
                validate_beam_drops({finish.room_id: finish}, snapshot["architecture_geometry"])
            levels, edges = finish_parts(finish, points)
            common = {
                "room_id": finish.room_id, "material_ref": finish.material_ref,
                "name": f"Ceiling · {room.get('name') or room['id']}",
                "floor_id": storey["id"], "floor_number": storey["floor_number"],
            }
            board = boards.get((str(finish.finish_id), finish.material_ref))
            thickness = float(board) / 1000 if board else .009 if finish.drops else display_thickness_m
            for index, (surface, height, drop) in enumerate(levels):
                identity = drop.drop_id if drop else (finish.finish_id if not index else f"{finish.finish_id}:{index}")
                ceilings.append({
                    **common, "id": identity, "area_m2": surface.area / 1_000_000,
                    "z_top_m": round(storey["elevation_m"] + height / 1000 + thickness, 6),
                    "thickness_m": thickness, "exterior_m": to_metres(surface.exterior.coords),
                    "holes_m": [to_metres(ring.coords) for ring in surface.interiors],
                    **({"finish_id": finish.finish_id, "part": "drop" if drop else "main",
                        "beam_id": drop.beam_id if drop else None} if finish.drops else {}),
                })
            by_drop = {drop.drop_id: drop for drop in finish.drops}
            for index, (owner, edge, low, high) in enumerate(edges):
                if high - low <= thickness * 1000:
                    continue  # The edge of the lower board already covers a step this small.
                # The return lies inside the lowered strip. Its measured area is the vertical face.
                host = Polygon(by_drop[owner].outline_mm)
                strip = edge.buffer(thickness * 1000, cap_style="flat").intersection(host)
                if strip.geom_type != "Polygon" or strip.is_empty:
                    raise ValueError(f"Ceiling return has no board on beam {by_drop[owner].beam_id}")
                ceilings.append({
                    **common, "id": f"{owner}:return:{index}", "finish_id": finish.finish_id,
                    "part": "return", "beam_id": by_drop[owner].beam_id,
                    "area_m2": edge.length * (high - low) / 1_000_000,
                    "z_top_m": round(storey["elevation_m"] + high / 1000, 6),
                    "thickness_m": (high - low) / 1000 - thickness,
                    "exterior_m": to_metres(strip.exterior.coords), "holes_m": [],
                })
    return ceilings


PARAPET_WALL_THICKNESS_M = 0.15
PARAPET_WALL_ABOVE_FINISHED_ROOF_M = 0.35
PARAPET_COPING_WIDTH_M = 0.20


def parapet_plan_spans_m(
    snapshot: dict[str, Any], roof: dict[str, Any],
) -> list[tuple[int, list[float], list[float], float, float]] | None:
    """Read the roof style and project the same parapet axes used in the IFC."""
    config = snapshot.get("roof")
    roof_config = config if isinstance(config, dict) else {}
    catalog = snapshot.get("catalog")
    catalog = catalog if isinstance(catalog, dict) else {}

    def unwrap(value: Any) -> Any:
        return value.get("value") if isinstance(value, dict) else value

    properties = roof.get("properties") or {}
    solved = properties.get("solved_geometry") or {}
    inputs = solved.get("inputs") or {}
    footprint = (properties.get("attachment_geometry") or {}).get("parking_outline_mm") or inputs.get("footprint_mm") or []
    if (len(solved.get("boundary_mm") or []) < 3 or len(footprint) < 3
            or str(roof.get("plane_label") or "").upper() == "R2-CARPORT"):
        return None
    hidden_styles = {"modern_parapet", "parapet", "hidden_roof"}
    modern_catalog = "modern" in str(unwrap(catalog.get("style_profile")) or "").lower()
    pitch = float(inputs.get("slope_deg") or roof.get("slope_deg") or 0.0)
    overhang = float(inputs.get("overhang_mm") or 0.0)
    is_mono_pitch = str(solved.get("roof_family") or "").lower() == "mono_pitch"
    if not (
        unwrap(roof_config.get("parapet")) is True
        or str(unwrap(roof_config.get("roof_style")) or "").lower() in hidden_styles
        or properties.get("parapet") is True
        or str(properties.get("roof_style") or "").lower() in hidden_styles
        or (is_mono_pitch and (overhang <= 50.0 or (modern_catalog and pitch <= 15.0)))
    ):
        return None

    points = [[round(float(p[0]) / 1000.0, 4), round(float(p[1]) / 1000.0, 4)] for p in footprint]
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    edges = [(points[(i + 1) % len(points)][0] - p[0],
              points[(i + 1) % len(points)][1] - p[1]) for i, p in enumerate(points)]
    rectangle = len(edges) == 4 and all(
        abs(dx * edges[(i + 1) % 4][0] + dy * edges[(i + 1) % 4][1]) < 1e-6
        for i, (dx, dy) in enumerate(edges)
    )
    center_offset = PARAPET_WALL_THICKNESS_M / 2 + 0.010
    result = []
    for index, p0 in enumerate(points):
        p1 = points[(index + 1) % len(points)]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        length = math.hypot(dx, dy)
        if length <= 0.25:
            continue
        ux, uy = dx / length, dy / length
        nx, ny = uy, -ux
        mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
        if nx * (mx - cx) + ny * (my - cy) < 0.0:
            nx, ny = -nx, -ny
        full_end = index % 2 == 0 if rectangle else abs(ux) >= abs(uy)
        extension = center_offset if full_end else center_offset - PARAPET_WALL_THICKNESS_M
        q0 = [round(p0[0] + nx * center_offset - ux * extension, 4),
              round(p0[1] + ny * center_offset - uy * extension, 4)]
        q1 = [round(p1[0] + nx * center_offset + ux * extension, 4),
              round(p1[1] + ny * center_offset + uy * extension, 4)]
        span_length = round(math.hypot(q1[0] - q0[0], q1[1] - q0[1]), 4)
        if span_length > 0.10:
            # The two returning caps meet the wider parallel caps at their inside edges.
            coping_length = span_length + PARAPET_COPING_WIDTH_M
            if rectangle and not full_end:
                coping_length -= 2 * (PARAPET_COPING_WIDTH_M - PARAPET_WALL_THICKNESS_M)
            result.append((index + 1, q0, q1, span_length, round(coping_length, 4)))
    return result


def _roof_face_finished_top_m(face: dict[str, Any]) -> float:
    vertices = face.get("vertices_wcs_m") or []
    thickness = float(face["thickness_m"])
    if not vertices:
        return float(face["eave_z_m"]) + thickness
    normal_z = float(face["normal"][2])
    # The IFC uses a vertical extrusion of this depth for its pitched panels.
    vertical_depth = thickness / normal_z if normal_z > 0.15 else thickness * normal_z
    return max(float(vertex[2]) for vertex in vertices) + vertical_depth


def coordination_layers(scene: dict[str, Any]) -> dict[str, Any]:
    """Keep WCS geometry and XY symbols separate. Missing levels stay absent."""
    san = scene.get("sanitary") or {}
    levels = {s["id"]: s["elevation_m"] for s in scene["storeys"]}
    layers: dict[str, Any] = {
        "power": [], "lighting": [], "xyz": [], "xy": [], "fixtures": san.get("fixtures", []),
        "missing_z": san.get("missing_z", 0), "schematic_ids": san.get("schematic_ids", []),
    }
    for pipe in san.get("pipes", []):
        measured = pipe["basis"] == "source_xyz_centerline"
        if measured and (len(pipe["points"]) < 2 or any(
            len(p) != 3 or not all(type(v) in (int, float) and math.isfinite(v) for v in p)
            for p in pipe["points"]
        )):
            raise ValueError("A 3D pipe requires a complete XYZ axis")
        layers["xyz" if measured else "xy"].append(pipe)
    seen = set()
    for device in scene.get("electrical_devices", []):
        if not device["id"] or device["id"] in seen:
            raise ValueError("Ambiguous electrical equipment identity")
        seen.add(device["id"])
        key = "lighting" if device["type"] in {"light", "switch"} else "power"
        height = device["mounting_height_m"]
        level = levels[device["floor_id"]]
        layers[key].append({**device, "z_m": None if height is None or level is None else level + height})
    if scene.get("electrical_routes"):
        layers["conduits"] = scene["electrical_routes"]
    if scene.get("site_routes"):
        layers.update(site_routes=scene["site_routes"], site_nodes=scene["site_nodes"], site_status=scene["site_status"])
    if scene.get("cooling_units"):
        layers.update(cooling_units=scene["cooling_units"], cooling_routes=scene["cooling_routes"])
    if scene.get("communication_points"):
        layers.update(communication_points=scene["communication_points"],
                      communication_routes=scene["communication_routes"])
    if "pipe_axis_review" in scene:
        layers["pipe_axis_review"] = scene["pipe_axis_review"]
    if "elevation_evidence" in san:
        layers["elevation_evidence"] = san["elevation_evidence"]
    if "hot_water" in san:
        layers["hot_water"] = san["hot_water"]
    return layers


def _check_combined_axis(geometry: dict[str, Any], calculation: dict[str, Any]) -> None:
    """The longitudinal design axis joins the supports, even on a square pad."""
    if not any("design_length_m" in row or "design_width_m" in row for row in (geometry, calculation)):
        return  # Legacy pads had neither design dimension.
    coords = calculation.get("column_coords_m") or []
    if len(coords) != 2 or geometry.get("column_coords_m") != coords:
        raise ValueError("Combined footing support coordinates disagree")
    (x1, y1), (x2, y2) = coords
    if y1 == y2 and x1 != x2:
        axis, span = "X", abs(x2 - x1)
    elif x1 == x2 and y1 != y2:
        axis, span = "Y", abs(y2 - y1)
    else:
        raise ValueError("Combined footing requires two distinct collinear supports on X or Y")
    along, across = ("width_m", "length_m") if axis == "X" else ("length_m", "width_m")
    for row in (calculation, geometry):
        if (row.get("long_axis") != axis or row.get("column_spacing_m") != round(span, 4)
                or row.get(along) != calculation.get("design_length_m")
                or row.get(across) != calculation.get("design_width_m")
                or row.get("design_width_m") != row.get(across)
                or row.get("design_length_m") != row.get(along)):
            raise ValueError("Combined footing axis or dimensions disagree with supports")


def _entry_levels(
    rule: dict[str, Any] | None, floor_m: float, drop_m: float, least: float,
) -> tuple[float, float, list[float]]:
    """Underside and thickness of the entry platform, and the step heights above the ground from the platform outwards."""
    if rule is None:  # The first Runs had two steps at fixed shares.
        ground = round(min(floor_m - 0.15, 0.0), 4)
        slab = round(max(0.15, floor_m - drop_m - ground), 4)
        return ground, slab, [round(max(least, slab * share), 4) for share in (0.66, 0.33)]
    top = round(floor_m - drop_m, 4)
    flight = entry_flight(rule, top)
    bottom = round(min(flight.ground_m, top - PAVING_M), 4)
    return bottom, round(top - bottom, 4), [round(step - flight.ground_m, 4) for step in flight.step_tops_m]


def compile_bim_3d_scene(
    *,
    design_run_id: str,
    project_name: str,
    project_code: str,
    spec_id: str,
    input_snapshot: dict[str, Any],
    civil_calc: dict[str, Any] | None = None,
    electrical_devices: list[dict[str, Any]] | None = None,
    electrical_routes: list[dict[str, Any]] | None = None,
    sanitary_calc: dict[str, Any] | None = None,
    sanitary_routes: list[dict[str, Any]] | None = None,
    service_panel: dict[str, Any] | None = None,
    cooling: dict[str, Any] | None = None,
    communication: dict[str, Any] | None = None,
    surge: dict[str, Any] | None = None,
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
    from app.services.opening_register import (
        classify_openings,
        numbers_on_walls,
        opening_marks,
        opening_schedule_type,
    )
    sources = classify_openings(arch.get("openings") or [], arch.get("rooms") or [])
    keys = [opening_schedule_type(op) for op in sources]
    marks = opening_marks([key for key in keys if key])
    numbers = numbers_on_walls(arch)
    for op, key in zip(sources, keys, strict=True):
        if key:
            op["opening_code"] = marks[key]
        op["opening_number"] = numbers.get(str(op.get("id")))
    walls, openings = _canonicalize_walls_and_openings(
        raw_walls=list(arch.get("walls") or []),
        raw_openings=sources,
        storey_by_id=storey_by_id,
        ground_storey=ground_storey,
        # Older runs used a nominal brick type. An allowance is not a wall specification.
        untyped_wall="wall_unspecified" if input_snapshot.get("wall_identity_rule") else "wall_brick_100",
    )

    # ── 5. 3D Staircases & Upper-Storey Stairwell Void Polygons ───────────
    guard_rows = list(anc.get("guards_v2") or [])
    stair_structures = {str(row["shaft_id"]): row for row in anc.get("stair_structures_v2") or []}
    stairs, upper_stair_voids = _build_stairs_and_voids(
        stair_shafts=list(anc.get("stair_shafts") or []),
        storeys=storeys,
        storey_by_id=storey_by_id,
        structures=stair_structures,
        rail_bars={str(g["source_id"]): int(g["infill"]["between"]) for g in guard_rows if g["kind"] == "stair_rail"},
    )
    edge_guards: list[dict[str, Any]] = []
    if guard_rows:
        from app.services.calculators.civil_v2.guard_design import guard_parts

        edge_guards = [{**{k: g[k] for k in ("id", "code", "kind", "source_id", "floor_id", "floor_number", "post", "status")},
                        "parts": guard_parts(g)} for g in guard_rows if g["kind"] != "stair_rail"]

    # ── 6. Floor Slabs (from floor_plate_source + auto stair void subtraction) ──
    slabs: list[dict[str, Any]] = []
    facade_envelopes: dict[str, Any] = {}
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

        # Stair voids are internal to the building envelope, even where they
        # remove part of the actual floor slab beside a wall.
        if regions and fl_slabs:
            envelope_parts = [Polygon(slab["exterior_m"], slab["holes_m"]) for slab in fl_slabs]
            envelope_parts.extend(void for number, void in upper_stair_voids if number == st["floor_number"])
            facade_envelopes[fid] = union_all(envelope_parts)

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

    # Subtract structural column footprints (+6 mm clearance) from stair flights/landings on the same floor (P2-02)
    if stairs and columns:
        from shapely.geometry import box as _sh_box
        from shapely.ops import unary_union as _unary_union

        cols_by_fl: dict[int, list[Polygon]] = defaultdict(list)
        for col in columns:
            half_w = float(col["width_m"]) / 2.0 + 0.006
            half_d = float(col["depth_m"]) / 2.0 + 0.006
            cx_c, cy_c = float(col["x_m"]), float(col["y_m"])
            cols_by_fl[int(col["floor_number"])].append(
                _sh_box(cx_c - half_w, cy_c - half_d, cx_c + half_w, cy_c + half_d)
            )
        for st_obj in stairs:
            fl_cols = cols_by_fl.get(int(st_obj.get("floor_number") or 1), [])
            if not fl_cols:
                continue
            col_union = _unary_union(fl_cols)

            def _clip_poly(pts_xy: list[list[float]]) -> list[list[float]]:
                if len(pts_xy) < 3:
                    return pts_xy
                poly = Polygon([(float(p[0]), float(p[1])) for p in pts_xy])
                if not poly.is_valid or not poly.intersects(col_union):
                    return pts_xy
                diff = poly.difference(col_union)
                if diff.is_empty:
                    return pts_xy
                target = max(diff.geoms, key=lambda g: g.area) if diff.geom_type == "MultiPolygon" else diff
                if target.geom_type != "Polygon" or target.area < 0.02:
                    return pts_xy
                return [[round(float(x), 4), round(float(y), 4)] for x, y in list(target.exterior.coords)[:-1]]

            for flt in st_obj.get("flights") or []:
                for step in flt.get("steps") or []:
                    step["polygon_m"] = _clip_poly(step["polygon_m"])
                for cap in flt.get("tread_caps") or []:
                    cap["polygon_m"] = _clip_poly(cap["polygon_m"])
                if "waist" in flt:
                    waist = flt["waist"]
                    segments = _clip_stair_waist(waist, col_union)
                    if segments != [waist]:
                        flt["waist_segments"] = segments
            for lnd in st_obj.get("landings") or []:
                lnd["polygon_m"] = _clip_poly(lnd["polygon_m"])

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
        top_z = round(foundation_top_level_m(
            fnd, ground_elevation_m=ground_storey["elevation_m"],
            slab_thickness_m=ground_storey["slab_thickness_m"],
        )[0], 4)
        actions_kn = {}
        if raw_fnds_v2:
            calculated = calculated_pads.get(code, fnd)
            if ftype == "combined" or calculated.get("foundation_type") == "combined":
                if ftype != calculated.get("foundation_type"):
                    raise ValueError("Combined footing type disagrees with calculation")
                _check_combined_axis(fnd, calculated)
            for action_key in ("service_p_kn", "factored_pu_kn"):
                value = calculated.get(action_key)
                if value is None:
                    continue
                if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
                    raise ValueError(f"Civil V2 footing {code} has invalid {action_key}.")
                if fnd.get(action_key) is not None and fnd[action_key] != value:
                    raise ValueError(f"Civil V2 footing {code} has inconsistent {action_key}.")
                actions_kn[action_key] = value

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
                **({"pedestals": [{"column_label": p["column_label"], "side_m": p["side_m"]} for p in fnd["pedestals"]]}
                   if fnd.get("pedestals") else {}),
                **({"actions_kn": actions_kn} if actions_kn else {}),
                **({"long_axis": fnd["long_axis"], "column_coords_m": fnd["column_coords_m"]}
                   if fnd.get("long_axis") and fnd.get("column_coords_m") else {}),
            }
        )
        if ftype == "pile_cap":
            pile_dia_m = round(float(fnd.get("pile_diameter_mm", 220.0)) / 1000.0, 4)
            pile_shape_kind = str(fnd.get("pile_type") or fnd.get("pile_shape") or "driven").lower()
            is_bored = "bore" in pile_shape_kind or "circ" in pile_shape_kind or "round" in pile_shape_kind
            # C4 and STR-CALC use the frozen cap register. A fallback display size
            # or a contradictory source must never establish a pile designation.
            cap = calculated_pads.get(code, {})
            size = cap.get("pile_diameter_mm")
            assumed_type = None
            if (
                cap.get("foundation_type") == "pile_cap" and size is not None
                and fnd.get("pile_diameter_mm") == size and pile_type(size) == "I-22"
                and all(str(row.get(key) or "").strip().lower() in {"", "driven", "square", "i-22"}
                        for row in (cap, fnd) for key in ("pile_type", "pile_shape"))
            ):
                assumed_type = pile_type(size)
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
                        **({"assumed_pile_type": assumed_type} if assumed_type else {}),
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
            ped_w, ped_d = (round(side, 4) for side in pedestal_size_m(matched_fnd, col, col["width_m"], col["depth_m"]))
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

    for shaft in anc.get("stair_shafts") or []:
        for post in stair_structures.get(str(shaft.get("id")), {}).get("posts") or ():
            pedestals.append({
                "id": f"post-{shaft['id']}-{post['code']}", "label": post["code"], "floor_id": ground_storey["id"],
                "floor_number": min_fl_num, "footing_code": post["host_beam_code"], "x_m": post["x_m"], "y_m": post["y_m"],
                "z_bottom_m": post["z_bottom_m"], "z_top_m": post["z_top_m"],
                "height_m": round(post["z_top_m"] - post["z_bottom_m"], 4), "width_m": post["side_m"], "depth_m": post["side_m"],
            })

    # ── 11. Roof Planes & Ridge/Hip Cap Members ───────────────────────────
    top_col_tops = [c["z_bottom_m"] + c["height_m"] for c in columns if c["floor_number"] == top_storey["floor_number"]]
    default_roof_z = round(max(top_col_tops) if top_col_tops else top_storey["elevation_m"] + 2.80, 4)
    raw_roof_planes = list(anc.get("roof_planes") or [])
    roof_planes: list[dict[str, Any]] = []
    roof_ridges: list[dict[str, Any]] = []
    for rp_idx, rp in enumerate(raw_roof_planes, start=1):
        plane_id = str(rp.get("id") or f"roof-{rp_idx}")
        plane_label = str(rp.get("plane_label") or f"R{rp_idx}")
        roof_storey = storey_by_id.get(str(rp.get("floor_id")), top_storey)
        solved = (rp.get("properties") or {}).get("solved_geometry") or {}
        faces = solved.get("faces") or []
        if faces:
            if (solved.get("units") or {}).get("coordinates") != "mm":
                raise ValueError("Lapin export requires roof-face coordinates in millimetres.")
            for face in faces:
                points = [[float(value) / 1000.0 for value in point] for point in face["vertices_mm"]]
                roof_planes.append(
                    {
                        "id": f"{plane_id}:{face['id']}",
                        "plane_id": plane_id,
                        "plane_label": plane_label,
                        "floor_id": roof_storey["id"],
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
                                "floor_id": roof_storey["id"],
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
                    "id": plane_id,
                    "plane_id": plane_id,
                    "plane_label": plane_label,
                    "floor_id": roof_storey["id"],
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

    main_roof_planes = [
        rp for rp in roof_planes if str(rp.get("plane_label") or "").upper() != "R2-CARPORT"
    ] or roof_planes
    eave_z_m = round(
        min(float(rp["eave_z_m"]) for rp in main_roof_planes) if main_roof_planes else default_roof_z,
        4,
    )

    # ── 12. Top-Storey Roof Tie Beams (RB-*) & King Posts (KP-*) ──────────
    # Only emit top-storey roof tie beams along spans borne by full-height roof-bearing
    # columns (never into open-terrace curb stubs from Civil V2) and covered by main_roof_planes.
    # Underlying Floor 2 slab beams (B2-*) remain intact in `beams` and Civil V2/BOQ.
    non_roof_col_ids = {
        str(c["id"])
        for c in raw_cols
        if (c.get("properties") or {}).get("terrace_curb_stub")
    }
    raw_beam_by_id = {str(b["id"]): b for b in raw_beams}
    roof_tie_beams: list[dict[str, Any]] = []
    designed = (arch.get("ancillary_geometry") or {}).get(ROOF_STRUCTURE)
    # A Run with a designed roof structure stores its own ring beams and steel posts.
    for ring in (designed or {}).get("ring_beams") or []:
        roof_tie_beams.append(
            {
                "id": f"rb-{ring['beam_id'] or ring['code']}",
                "code": ring["code"],
                "floor_id": top_storey["id"],
                "floor_number": top_storey["floor_number"],
                "start_m": [v / 1000 for v in ring["start_mm"]],
                "end_m": [v / 1000 for v in ring["end_mm"]],
                "length_m": ring["length_mm"] / 1000,
                "width_m": ring["design"]["width_mm"] / 1000,
                "depth_m": ring["design"]["depth_mm"] / 1000,
                "top_z_m": ring["top_mm"] / 1000,
                "source_status": "calculated_preliminary_ring_beam",
            }
        )
    top_fl_beams = [] if designed else [b for b in beams if b["floor_number"] == top_storey["floor_number"]]
    for rb_idx, bm in enumerate(top_fl_beams, start=1):
        raw_bm = raw_beam_by_id.get(bm["id"]) or {}
        storey_col_ids = {str(cid) for cid in (raw_bm.get("storey_column_ids") or [])}
        if raw_bm.get("role") or storey_col_ids & non_roof_col_ids:
            continue
        mx_b = (bm["start_m"][0] + bm["end_m"][0]) / 2.0
        my_b = (bm["start_m"][1] + bm["end_m"][1]) / 2.0
        if main_roof_planes and _roof_elevation_at_xy(mx_b, my_b, main_roof_planes) is None:
            continue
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
        if designed or col["floor_number"] != top_storey["floor_number"]:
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

    # ── 13b. Thai Contemporary Roof Fascia (เชิงชาย) / Soffit OR Modern Parapet (P3-02) ──
    brief_cfg = input_snapshot.get("brief_configuration")
    pilot_cfg = brief_cfg.get("pilot_layout") if isinstance(brief_cfg, dict) else None
    pilot_archetype = str(pilot_cfg.get("archetype_id") or "") if isinstance(pilot_cfg, dict) else ""
    style = house_style(pilot_archetype)
    roof_fascia: list[dict[str, Any]] = []
    roof_soffit: list[dict[str, Any]] = []
    boards_follow_design = follows_design(input_snapshot)
    eave_boards: list[dict[str, Any]] = []
    parapet_walls: list[dict[str, Any]] = []
    for rp_idx, rp in enumerate(raw_roof_planes, start=1):
        rp_props = rp.get("properties") or {}
        solved = rp_props.get("solved_geometry") or {}
        bnd_mm = solved.get("boundary_mm") or []
        attachment = rp_props.get("attachment_geometry") or {}
        fp_mm = attachment.get("parking_outline_mm") or (solved.get("inputs") or {}).get("footprint_mm") or []
        if len(bnd_mm) < 3:
            continue
        ez_m = float(solved.get("eave_elevation_mm", eave_z_m * 1000.0)) / 1000.0
        roof_storey = storey_by_id.get(str(rp.get("floor_id")), top_storey)
        # MUJI flat-canopy carport portal frame: wrap the 3 free carport edges in a clean
        # plastered parapet beam with warm soffit underneath so no floating gap or dark edge shows.
        if (
            style.carport_parapet
            and str(rp.get("plane_label") or "").upper() == "R2-CARPORT"
            and len(fp_mm) >= 3
        ):
            source_plane_id = str(rp.get("id") or f"roof-{rp_idx}")
            finished_roof_z_m = max(
                (_roof_face_finished_top_m(face)
                 for face in roof_planes if face.get("plane_id") == source_plane_id),
                default=ez_m + 0.15,
            )
            eave_xy = [[round(float(p[0]) / 1000.0, 4), round(float(p[1]) / 1000.0, 4)] for p in bnd_mm]
            attach_x_mm = attachment.get("exterior_face_x_mm")
            attach_x_m = float(attach_x_mm) / 1000.0 if attach_x_mm is not None else None
            portal_thick = 0.18
            cp_pitch = float(rp.get("slope_deg") or (solved.get("inputs") or {}).get("slope_deg") or 5.0)
            if cp_pitch <= 2.5 or ez_m < default_roof_z - 0.05:
                portal_bot = round(ez_m - 0.08, 4)
                portal_top = round(finished_roof_z_m + 0.02, 4)
            else:
                portal_bot = round(min(ez_m, default_roof_z) - 0.14, 4)
                portal_top = round(finished_roof_z_m + 0.02, 4)
            portal_h = round(max(0.32, portal_top - portal_bot), 4)
            # Expand the 3 free outer portal faces 18 mm proud of eave_xy so the plastered
            # fascia cleanly encases R2-CARPORT's roof edge with zero coplanar WebGL Z-fighting,
            # using exact butt joints (no corner notch, no overlapping faces).
            wrap_out = 0.018
            half_t = portal_thick / 2.0
            e_min_x = min(p[0] for p in eave_xy)
            e_max_x = max(p[0] for p in eave_xy)
            e_min_y = min(p[1] for p in eave_xy)
            e_max_y = max(p[1] for p in eave_xy)
            att_right = attach_x_m is not None and abs(e_max_x - attach_x_m) <= 0.05
            att_left = attach_x_m is not None and abs(e_min_x - attach_x_m) <= 0.05
            ox0 = e_min_x if att_left else e_min_x - wrap_out
            ox1 = e_max_x if att_right else e_max_x + wrap_out
            oy0 = e_min_y - wrap_out
            oy1 = e_max_y + wrap_out
            portal_spans: list[tuple[list[float], list[float]]] = []
            if att_right:
                outer_x_c = ox0 + half_t
                x_inner = ox0 + portal_thick
                portal_spans = [
                    ([round(outer_x_c, 4), round(oy0, 4)], [round(outer_x_c, 4), round(oy1, 4)]),
                    ([round(x_inner, 4), round(oy0 + half_t, 4)], [round(ox1, 4), round(oy0 + half_t, 4)]),
                    ([round(x_inner, 4), round(oy1 - half_t, 4)], [round(ox1, 4), round(oy1 - half_t, 4)]),
                ]
            elif att_left:
                outer_x_c = ox1 - half_t
                x_inner = ox1 - portal_thick
                portal_spans = [
                    ([round(outer_x_c, 4), round(oy0, 4)], [round(outer_x_c, 4), round(oy1, 4)]),
                    ([round(ox0, 4), round(oy0 + half_t, 4)], [round(x_inner, 4), round(oy0 + half_t, 4)]),
                    ([round(ox0, 4), round(oy1 - half_t, 4)], [round(x_inner, 4), round(oy1 - half_t, 4)]),
                ]
            else:
                portal_spans = [
                    ([round(ox0 + half_t, 4), round(oy0, 4)], [round(ox0 + half_t, 4), round(oy1, 4)]),
                    ([round(ox0 + portal_thick, 4), round(oy0 + half_t, 4)], [round(ox1, 4), round(oy0 + half_t, 4)]),
                    ([round(ox0 + portal_thick, 4), round(oy1 - half_t, 4)], [round(ox1, 4), round(oy1 - half_t, 4)]),
                ]
            for idx_e, (q0, q1) in enumerate(portal_spans, start=1):
                span_m = round(math.hypot(q1[0] - q0[0], q1[1] - q0[1]), 4)
                if span_m <= 0.05:
                    continue
                parapet_walls.append({
                    "id": f"carport-portal-{rp_idx}-e{idx_e}",
                    "name": f"Carport Portal Fascia {rp_idx}-{idx_e}",
                    "floor_id": roof_storey["id"],
                    "start_m": q0,
                    "end_m": q1,
                    "length_m": span_m,
                    "thickness_m": portal_thick,
                    "height_m": portal_h,
                    "z_bottom_m": portal_bot,
                    "style_key": "wall_ext",
                    "coping_style_key": "wall_ext",
                    "coping_length_m": span_m,
                    "coping_width_m": round(portal_thick + 0.006, 4),
                    "coping_height_m": 0.025,
                })
            # Canopy underside soffit (roof_soffit layer, z ~ 3.24 m) closes the outer
            # portal framing visually; distinct from PARK-01 room ceiling finish (ceilings
            # layer / ARCH-SOFFIT-V3 at FFL + 2.60 m = 3.10 m, measured once in preliminary_boq).
            cp_poly = Polygon(eave_xy)
            soffit_poly = cp_poly.buffer(-0.04, join_style=2) if cp_poly.is_valid else cp_poly
            soffit_xy = (
                [[round(float(x), 4), round(float(y), 4)] for x, y in list(soffit_poly.exterior.coords)[:-1]]
                if isinstance(soffit_poly, Polygon) and soffit_poly.is_valid and soffit_poly.area > 0.2
                else eave_xy
            )
            roof_soffit.append({
                "id": f"soffit-carport-{rp_idx}",
                "name": f"Carport Canopy Soffit {rp_idx}",
                "floor_id": roof_storey["id"],
                "z_bottom_m": round(portal_bot + 0.02, 4),
                "thickness_m": 0.03,
                "exterior_m": soffit_xy,
                "holes_m": [],
            })
            continue
        parapet_spans = parapet_plan_spans_m(input_snapshot, rp)
        if parapet_spans is not None:
            source_plane_id = str(rp.get("id") or f"roof-{rp_idx}")
            finished_roof_z_m = max(
                (_roof_face_finished_top_m(face)
                 for face in roof_planes if face.get("plane_id") == source_plane_id),
                default=ez_m,
            )
            parapet_bot = round(ez_m + 0.005, 4)
            # Round outward at the scene's 0.1 mm resolution so the minimum is retained.
            minimum_top_m = finished_roof_z_m + PARAPET_WALL_ABOVE_FINISHED_ROOF_M
            parapet_top = math.ceil(minimum_top_m * 10000 - 1e-9) / 10000
            parapet_h = round(parapet_top - parapet_bot, 4)
            for number, q0, q1, length_m, coping_length_m in parapet_spans:
                parapet_walls.append({
                    "id": f"parapet-{rp_idx}-e{number}",
                    "name": f"Parapet Wall {rp_idx}-{number}",
                    "floor_id": roof_storey["id"],
                    "start_m": q0,
                    "end_m": q1,
                    "length_m": length_m,
                    "thickness_m": PARAPET_WALL_THICKNESS_M,
                    "height_m": parapet_h,
                    "z_bottom_m": parapet_bot,
                    "style_key": "wall_ext",
                    "coping_length_m": coping_length_m,
                    "coping_width_m": PARAPET_COPING_WIDTH_M,
                    "coping_height_m": 0.045,
                })
            continue

        eave_xy = [[round(float(p[0]) / 1000.0, 4), round(float(p[1]) / 1000.0, 4)] for p in bnd_mm]
        # Gable verges are sloped roof edges. A horizontal fascia at their base
        # would cut across the blank gable face instead of following an eave.
        fascia_h, fascia_drop_m, soffit_drop_m = style.fascia_height_m, style.fascia_drop_m, style.soffit_drop_m
        board = eave_board(rp.get("properties")) if boards_follow_design else None
        if board and board["level_mm"] is not None:
            eave_boards.append(board)
            soffit_drop_m = ez_m - board["level_mm"] / 1000
            # The fascia board closes the drop. Its lower edge stands 2 mm below the eave board as a drip.
            fascia_h, fascia_drop_m = round(soffit_drop_m, 4), soffit_drop_m + 0.002
        for edge_i, (start, end) in enumerate(solved.get("eaves") or []):
            p0 = [round(float(value) / 1000.0, 4) for value in start[:2]]
            p1 = [round(float(value) / 1000.0, 4) for value in end[:2]]
            elen = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            if elen <= 0.05:
                continue
            roof_fascia.append({
                "id": f"fascia-{rp_idx}-e{edge_i + 1}",
                "name": f"Roof Fascia {rp_idx}-{edge_i + 1}",
                "floor_id": roof_storey["id"],
                "start_m": p0,
                "end_m": p1,
                "length_m": round(elen, 4),
                "thickness_m": 0.03,
                "height_m": fascia_h,
                "z_bottom_m": round(ez_m - fascia_drop_m, 4),
            })
        # Horizontal eave soffit closing overhang underside to exterior wall envelope.
        # For gable roofs, emit horizontal soffits only along the horizontal eave edges
        # so no flat horizontal shelf protrudes across the sloped triangular gable faces.
        if len(fp_mm) >= 3:
            fp_xy = [[round(float(p[0]) / 1000.0, 4), round(float(p[1]) / 1000.0, 4)] for p in fp_mm]
            outer_p = Polygon(eave_xy)
            inner_p = Polygon(fp_xy)
            if outer_p.is_valid and inner_p.is_valid and outer_p.area > inner_p.area + 0.05:
                ring_diff = outer_p.difference(inner_p)
                if str(solved.get("roof_family") or "").lower() == "gable" and solved.get("eaves"):
                    ox0, oy0, ox1, oy1 = outer_p.bounds
                    ix0, iy0, ix1, iy1 = inner_p.bounds
                    eave_strips: list[Polygon] = []
                    for start, end in solved.get("eaves") or []:
                        sx_e, sy_e = float(start[0]) / 1000.0, float(start[1]) / 1000.0
                        ex_e, ey_e = float(end[0]) / 1000.0, float(end[1]) / 1000.0
                        if abs(sy_e - ey_e) <= 0.02:
                            if sy_e <= iy0 + 0.02:
                                eave_strips.append(box(ix0, oy0, ix1, iy0))
                            elif sy_e >= iy1 - 0.02:
                                eave_strips.append(box(ix0, iy1, ix1, oy1))
                        elif abs(sx_e - ex_e) <= 0.02:
                            if sx_e <= ix0 + 0.02:
                                eave_strips.append(box(ox0, iy0, ix0, iy1))
                            elif sx_e >= ix1 - 0.02:
                                eave_strips.append(box(ix1, iy0, ox1, iy1))
                    if eave_strips:
                        whole_ring = ring_diff
                        ring_diff = ring_diff.intersection(union_all(eave_strips))
                        if board and board["level_mm"] is not None:
                            # E3 and BOQ-ARCH count the board under the verge too. Here it follows the roof slope.
                            roof_soffit.extend(_verge_boards(
                                whole_ring.difference(ring_diff), solved["faces"], soffit_drop_m, rp_idx, roof_storey["id"]))
                parts = [ring_diff] if isinstance(ring_diff, Polygon) else (
                    list(ring_diff.geoms) if isinstance(ring_diff, MultiPolygon) else []
                )
                for p_i, part in enumerate(parts, 1):
                    if part.area <= 0.05:
                        continue
                    ext_c = [[round(float(x), 4), round(float(y), 4)] for x, y in list(part.exterior.coords)[:-1]]
                    holes_c = [
                        [[round(float(x), 4), round(float(y), 4)] for x, y in list(r.coords)[:-1]]
                        for r in part.interiors if len(r.coords) >= 4
                    ]
                    if len(ext_c) >= 3:
                        roof_soffit.append({
                            "id": f"soffit-{rp_idx}-{p_i}",
                            "name": f"Roof Eave Soffit {rp_idx}-{p_i}",
                            "floor_id": roof_storey["id"],
                            "z_bottom_m": round(ez_m - soffit_drop_m, 4),
                            "thickness_m": 0.025,
                            "exterior_m": ext_c,
                            "holes_m": holes_c,
                        })

    # ── 13b2. Inter-storey architectural fascia trim bands & plinth reveals (presentation-only, 0 BOQ drift, P3-02) ──
    storey_trim_bands: list[dict[str, Any]] = []
    if walls:
        all_ext_xs = [p for w in walls if w.get("is_exterior") for p in (w["start_m"][0], w["end_m"][0])]
        all_ext_ys = [p for w in walls if w.get("is_exterior") for p in (w["start_m"][1], w["end_m"][1])]
        cx_bldg = (min(all_ext_xs) + max(all_ext_xs)) / 2.0 if all_ext_xs else 0.0
        cy_bldg = (min(all_ext_ys) + max(all_ext_ys)) / 2.0 if all_ext_ys else 0.0
        for w in walls:
            if not w.get("is_exterior") or w["length_m"] < 0.30:
                continue
            sx, sy = w["start_m"]
            ex, ey = w["end_m"]
            mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0
            ux, uy = (ex - sx) / w["length_m"], (ey - sy) / w["length_m"]
            nx, ny = -uy, ux
            envelope = facade_envelopes.get(w["floor_id"])
            if envelope is None:
                if nx * (mx - cx_bldg) + ny * (my - cy_bldg) < 0:
                    nx, ny = -nx, -ny
            else:
                probe = w["thickness_m"] / 2.0 + 0.015
                plus_inside = envelope.covers(Point(mx + nx * probe, my + ny * probe))
                minus_inside = envelope.covers(Point(mx - nx * probe, my - ny * probe))
                if plus_inside == minus_inside:
                    continue
                if plus_inside:
                    nx, ny = -nx, -ny
            # Sit 2 mm proud of exterior wall face (zero solid overlap -> 0 Lapin clashes)
            band_thick = 0.025
            out_off = w["thickness_m"] / 2.0 + band_thick / 2.0 + 0.002
            bx0, by0 = round(sx + nx * out_off, 4), round(sy + ny * out_off, 4)
            bx1, by1 = round(ex + nx * out_off, 4), round(ey + ny * out_off, 4)
            fl_n = int(w["floor_number"])
            st_w = storey_by_id.get(w["floor_id"], ground_storey)
            if fl_n >= 2:
                # Inter-storey horizontal reveal band (บัวแบ่งชั้น)
                storey_trim_bands.append({
                    "id": f"trim-band-{w['id']}",
                    "name": f"Inter-Storey Trim F{fl_n}",
                    "floor_id": w["floor_id"],
                    "start_m": [bx0, by0],
                    "end_m": [bx1, by1],
                    "length_m": w["length_m"],
                    "thickness_m": band_thick,
                    "height_m": 0.16,
                    "z_bottom_m": round(st_w["elevation_m"] - 0.14, 4),
                    "style_key": "trim_band",
                })
            elif fl_n == 1:
                # Ground plinth trim band (บัวฐานอาคาร)
                storey_trim_bands.append({
                    "id": f"plinth-band-{w['id']}",
                    "name": "Ground Plinth Trim",
                    "floor_id": w["floor_id"],
                    "start_m": [bx0, by0],
                    "end_m": [bx1, by1],
                    "length_m": w["length_m"],
                    "thickness_m": band_thick,
                    "height_m": 0.12,
                    "z_bottom_m": round(st_w["elevation_m"] - 0.12, 4),
                    "style_key": "trim_band",
                })

    # ── 13c. Thai Contemporary Entry Porch & Canopy (visual architectural detail, non-BOQ) ──
    entry_porch: list[dict[str, Any]] = []
    entry_rule = read_basis(input_snapshot)
    f1_walls_by_id = {w["id"]: w for w in walls if w["floor_id"] == ground_storey["id"]}
    f1_xs = [p for w in f1_walls_by_id.values() for p in (w["start_m"][0], w["end_m"][0])]
    f1_ys = [p for w in f1_walls_by_id.values() for p in (w["start_m"][1], w["end_m"][1])]
    bldg_cx = (min(f1_xs) + max(f1_xs)) / 2.0 if f1_xs else 0.0
    bldg_cy = (min(f1_ys) + max(f1_ys)) / 2.0 if f1_ys else 0.0
    park_centroid: tuple[float, float] | None = None
    if style.entry == "recessed":
        raw_bnds_by_rm: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for bnd in arch.get("boundaries") or []:
            raw_bnds_by_rm[str(bnd.get("room_id") or "")].append(bnd)
        for rm in arch.get("rooms") or []:
            if str(rm.get("room_type") or "").lower() == "parking":
                rb = raw_bnds_by_rm.get(str(rm.get("id") or ""), [])
                if rb:
                    park_centroid = (
                        sum(float(b["x_m"]) for b in rb) / len(rb),
                        sum(float(b["y_m"]) for b in rb) / len(rb),
                    )
                    break
    for op in openings:
        if op["floor_id"] != ground_storey["id"] or op.get("opening_subtype") != "entry_single_swing":
            continue
        host_w = f1_walls_by_id.get(str(op.get("host_wall_id") or ""))
        if host_w is None or not host_w.get("is_exterior"):
            continue
        rad = math.radians(float(op["angle_deg"]))
        ux, uy = math.cos(rad), math.sin(rad)
        nx, ny = -uy, ux
        cx, cy = op["center_m"]
        # Orient normal outward away from building centroid
        if nx * (cx - bldg_cx) + ny * (cy - bldg_cy) < 0:
            nx, ny = -nx, -ny
        wt = float(op["wall_thickness_m"])
        g_elev = ground_storey["elevation_m"]
        if style.entry == "recessed" and park_centroid is not None:
            # MUJI recessed entrance sheltered by the main gable eave + warm wood alcove:
            # full-width grounded porch platform, two crisp concrete steps, slender porch post
            # on the far side of the timber entry door from the carport, and no protruding black awning.
            wsx, wsy = host_w["start_m"]
            wex, wey = host_w["end_m"]
            wmx, wmy = (wsx + wex) / 2.0, (wsy + wey) / 2.0
            porch_w = round(float(host_w["length_m"]), 4)
            recess_d = 0.60
            porch_d = round(recess_d + 0.25, 4)
            out_off = wt / 2.0 + porch_d / 2.0
            ground_z, slab_h, step_heights = _entry_levels(entry_rule, g_elev, 0.02, 0.08)
            entry_porch.append({
                "id": f"porch-slab-{op['id']}",
                "name": "MUJI Recessed Entry Porch Slab",
                "floor_id": ground_storey["id"],
                "center_m": [round(wmx + nx * out_off, 4), round(wmy + ny * out_off, 4)],
                "angle_deg": op["angle_deg"],
                "width_m": porch_w,
                "depth_m": porch_d,
                "z_bottom_m": ground_z,
                "height_m": slab_h,
                "style_key": "concrete",
            })
            step_d = 0.30
            for step_i, step_h in enumerate(step_heights, start=1):
                step_off = wt / 2.0 + porch_d + (step_i - 0.5) * step_d
                entry_porch.append({
                    "id": f"porch-step-{step_i}-{op['id']}",
                    "name": f"MUJI Entry Porch Step {step_i}",
                    "floor_id": ground_storey["id"],
                    "center_m": [round(wmx + nx * step_off, 4), round(wmy + ny * step_off, 4)],
                    "angle_deg": op["angle_deg"],
                    "width_m": porch_w,
                    "depth_m": step_d,
                    "z_bottom_m": ground_z,
                    "height_m": step_h,
                    "style_key": "stair",
                })
            # Slender plastered porch post on the far side of the entry door from the carport.
            away_dir = 1.0 if ((cx - park_centroid[0]) * ux + (cy - park_centroid[1]) * uy) >= 0.0 else -1.0
            post_along = away_dir * (float(op["width_m"]) / 2.0 + 0.14)
            post_out = wt / 2.0 + recess_d
            post_z0 = round(ground_z + slab_h, 4)
            # The board over the entry is the eave board running on to the front door, at the same level.
            entry_board = next((b for b in eave_boards if b["house"].buffer(1).covers(Point(cx * 1000, cy * 1000))), None)
            soffit_z_muji = round(entry_board["level_mm"] / 1000 if entry_board else eave_z_m - 0.075, 4)
            post_top = round(max(post_z0 + 2.20, soffit_z_muji), 4)
            entry_porch.append({
                "id": f"porch-post-{op['id']}",
                "name": "MUJI Entry Porch Post",
                "floor_id": ground_storey["id"],
                "center_m": [
                    round(cx + ux * post_along + nx * post_out, 4),
                    round(cy + uy * post_along + ny * post_out, 4),
                ],
                "angle_deg": op["angle_deg"],
                "width_m": 0.16,
                "depth_m": 0.16,
                "z_bottom_m": post_z0,
                "height_m": round(post_top - post_z0, 4),
                "style_key": "col_plastered",
            })
            # Warm vertical oak accent cladding lining the recessed entry alcove
            # (trimmed cleanly below the porch soffit so nothing pokes into the roof).
            door_t = (cx - wsx) * ux + (cy - wsy) * uy
            wall_len = float(host_w["length_m"])
            jamb_far = door_t + away_dir * (float(op["width_m"]) / 2.0 + 0.02)
            end_far = wall_len if away_dir > 0 else 0.0
            wood_span = abs(end_far - jamb_far)
            wood_h = round(max(2.10, min(float(host_w["height_m"]), soffit_z_muji - g_elev)), 4)
            if wood_span > 0.08:
                wood_mid_t = 0.5 * (jamb_far + end_far)
                wood_out = wt / 2.0 + 0.015
                entry_porch.append({
                    "id": f"porch-wood-back-{op['id']}",
                    "name": "MUJI Recessed Entry Wood Cladding",
                    "floor_id": ground_storey["id"],
                    "center_m": [
                        round(wsx + ux * wood_mid_t + nx * wood_out, 4),
                        round(wsy + uy * wood_mid_t + ny * wood_out, 4),
                    ],
                    "angle_deg": op["angle_deg"],
                    "width_m": round(wood_span, 4),
                    "depth_m": 0.024,
                    "z_bottom_m": g_elev,
                    "height_m": wood_h,
                    "style_key": "door_leaf",
                })
            return_in = end_far - away_dir * 0.015
            return_out = wt / 2.0 + recess_d / 2.0
            entry_porch.append({
                "id": f"porch-wood-side-{op['id']}",
                "name": "MUJI Recessed Entry Return Wood Cladding",
                "floor_id": ground_storey["id"],
                "center_m": [
                    round(wsx + ux * return_in + nx * return_out, 4),
                    round(wsy + uy * return_in + ny * return_out, 4),
                ],
                "angle_deg": op["angle_deg"],
                "width_m": 0.024,
                "depth_m": round(recess_d - 0.02, 4),
                "z_bottom_m": g_elev,
                "height_m": wood_h,
                "style_key": "door_leaf",
            })
            # Continuous warm wood porch ceiling soffit closing the 0.60 m recess under the gable eave.
            soffit_d = recess_d + 0.12
            p_a = [round(wsx + nx * (wt / 2.0), 4), round(wsy + ny * (wt / 2.0), 4)]
            p_b = [round(wex + nx * (wt / 2.0), 4), round(wey + ny * (wt / 2.0), 4)]
            p_c = [round(wex + nx * (wt / 2.0 + soffit_d), 4), round(wey + ny * (wt / 2.0 + soffit_d), 4)]
            p_d = [round(wsx + nx * (wt / 2.0 + soffit_d), 4), round(wsy + ny * (wt / 2.0 + soffit_d), 4)]
            recess: list[list[float]] | None = [p_a, p_b, p_c, p_d]
            if entry_board:
                # Beyond the building outline the eave board already covers the porch.
                # A Run with an entrance light takes the outline that BOQ-ARCH bills.
                house_mm = [list(p) for p in entry_board["house"].exterior.coords[:-1]]
                light = entry_light(arch) if input_snapshot.get("entry_light") else None
                inside = (entry_recess(arch, light, house_mm) if light else None) or Polygon(
                    [p_a, p_b, p_c, p_d]).intersection(Polygon([(x / 1000, y / 1000) for x, y in house_mm]))
                recess = ([[round(x, 4), round(y, 4)] for x, y in list(inside.exterior.coords)[:-1]]
                          if isinstance(inside, Polygon) and inside.area > 0.01 else None)
            if recess:
                roof_soffit.append({
                    "id": f"soffit-porch-recess-{op['id']}",
                    "name": "MUJI Recessed Entry Porch Soffit",
                    "floor_id": ground_storey["id"],
                    "z_bottom_m": soffit_z_muji,
                    "thickness_m": 0.025,
                    "exterior_m": recess,
                    "holes_m": [],
                })
            break
        if style.entry == "portico":
            # HIP integrated entry portico (grounded platform, 2 steps, plastered overhead
            # beam aligned to F2 slab fascia, outer corner post, and upper-wing timber cladding).
            wsx, wsy = host_w["start_m"]
            wex, wey = host_w["end_m"]
            wmx, wmy = (wsx + wex) / 2.0, (wsy + wey) / 2.0
            porch_w = round(float(host_w["length_m"]), 4)
            porch_d = 1.15
            out_off = wt / 2.0 + porch_d / 2.0
            ground_z, slab_h, step_heights = _entry_levels(entry_rule, g_elev, 0.0, 0.06)
            entry_porch.append({
                "id": f"porch-slab-{op['id']}",
                "name": "HIP Entry Portico Slab",
                "floor_id": ground_storey["id"],
                "center_m": [round(wmx + nx * out_off, 4), round(wmy + ny * out_off, 4)],
                "angle_deg": op["angle_deg"],
                "width_m": porch_w,
                "depth_m": porch_d,
                "z_bottom_m": ground_z,
                "height_m": slab_h,
                "style_key": "concrete",
            })
            step_d = 0.30
            for step_i, step_h in enumerate(step_heights, start=1):
                step_off = wt / 2.0 + porch_d + (step_i - 0.5) * step_d
                entry_porch.append({
                    "id": f"porch-step-{step_i}-{op['id']}",
                    "name": f"HIP Entry Portico Step {step_i}",
                    "floor_id": ground_storey["id"],
                    "center_m": [round(wmx + nx * step_off, 4), round(wmy + ny * step_off, 4)],
                    "angle_deg": op["angle_deg"],
                    "width_m": porch_w,
                    "depth_m": step_d,
                    "z_bottom_m": ground_z,
                    "height_m": step_h,
                    "style_key": "stair",
                })
            # Overhead plastered portico fascia aligned with Floor 2 slab edge.
            f2_st = next((s for s in storeys if s["floor_number"] == 2), None)
            portico_top = round(float(f2_st["elevation_m"]) if f2_st else g_elev + float(host_w["height_m"]), 4)
            portico_h = 0.24
            portico_bot = round(portico_top - portico_h, 4)
            entry_porch.append({
                "id": f"porch-portico-slab-{op['id']}",
                "name": "HIP Entry Portico Overhead Beam",
                "floor_id": ground_storey["id"],
                "center_m": [round(wmx + nx * out_off, 4), round(wmy + ny * out_off, 4)],
                "angle_deg": op["angle_deg"],
                "width_m": porch_w,
                "depth_m": porch_d,
                "z_bottom_m": portico_bot,
                "height_m": portico_h,
                "style_key": "wall_ext",
            })
            # Corner portico columns supporting the entry portico outer edge.
            post_z0 = round(ground_z + slab_h, 4)
            post_h = round(max(2.10, portico_bot - post_z0), 4)
            post_out = wt / 2.0 + porch_d - 0.10
            for end_idx, sign in ((1, -1.0), (2, 1.0)):
                half_span = max(0.20, porch_w / 2.0 - 0.10)
                entry_porch.append({
                    "id": f"porch-post-{end_idx}-{op['id']}",
                    "name": f"HIP Entry Portico Post {end_idx}",
                    "floor_id": ground_storey["id"],
                    "center_m": [
                        round(wmx + ux * (sign * half_span) + nx * post_out, 4),
                        round(wmy + uy * (sign * half_span) + ny * post_out, 4),
                    ],
                    "angle_deg": op["angle_deg"],
                    "width_m": 0.20,
                    "depth_m": 0.20,
                    "z_bottom_m": post_z0,
                    "height_m": post_h,
                    "style_key": "col_plastered",
                })
            # Warm vertical wood cladding accent on the upper-right FOYER-02 front facade,
            # segmented cleanly around any window opening so glazing is never occluded.
            if f2_st is not None:
                f2_front = next(
                    (
                        w for w in walls
                        if w["floor_id"] == f2_st["id"]
                        and w.get("is_exterior")
                        and abs((w["start_m"][0] + w["end_m"][0]) / 2.0 - wmx) < 0.25
                        and abs((w["start_m"][1] + w["end_m"][1]) / 2.0 - wmy) < 0.25
                    ),
                    None,
                )
                if f2_front is not None:
                    f2_sx, f2_sy = f2_front["start_m"]
                    f2_ex, f2_ey = f2_front["end_m"]
                    f2_len = float(f2_front["length_m"])
                    f2_ux = (f2_ex - f2_sx) / f2_len
                    f2_uy = (f2_ey - f2_sy) / f2_len
                    f2_z0 = float(f2_st["elevation_m"])
                    f2_h = round(min(float(f2_front["height_m"]), max(2.20, eave_z_m - f2_z0)), 4)
                    # Keep cladding 9 mm recessed behind 200 mm corner columns and inset past
                    # any Floor 2 column at either wall end to eliminate corner Z-fighting.
                    clad_thick = 0.016
                    clad_out = float(f2_front["thickness_m"]) / 2.0 + clad_thick / 2.0
                    f2_cols = [c for c in columns if c["floor_id"] == f2_st["id"]]
                    start_pad = (
                        0.11
                        if any(math.hypot(c["x_m"] - f2_sx, c["y_m"] - f2_sy) < 0.25 for c in f2_cols)
                        else 0.0
                    )
                    end_pad = (
                        0.11
                        if any(math.hypot(c["x_m"] - f2_ex, c["y_m"] - f2_ey) < 0.25 for c in f2_cols)
                        else 0.0
                    )
                    f2_end = max(start_pad, f2_len - end_pad)
                    f2_ops = sorted(
                        (o for o in openings if o.get("host_wall_id") == f2_front["id"]),
                        key=lambda o: float(o.get("position_along_wall_m", 0.0)),
                    )
                    cur_t = start_pad
                    seg_i = 0
                    for fop in f2_ops:
                        t0 = max(cur_t, float(fop["position_along_wall_m"]) - 0.02)
                        t1 = min(f2_end, float(fop["position_along_wall_m"]) + float(fop["width_m"]) + 0.02)
                        if t0 - cur_t > 0.06:
                            seg_i += 1
                            tm = 0.5 * (cur_t + t0)
                            entry_porch.append({
                                "id": f"hip-upper-clad-{seg_i}-{f2_front['id']}",
                                "name": "HIP Upper Wing Wood Cladding",
                                "floor_id": f2_st["id"],
                                "center_m": [
                                    round(f2_sx + f2_ux * tm + nx * clad_out, 4),
                                    round(f2_sy + f2_uy * tm + ny * clad_out, 4),
                                ],
                                "angle_deg": round(math.degrees(math.atan2(f2_uy, f2_ux)), 3),
                                "width_m": round(t0 - cur_t, 4),
                                "depth_m": clad_thick,
                                "z_bottom_m": f2_z0,
                                "height_m": f2_h,
                                "style_key": "door_leaf",
                            })
                        if t1 - t0 > 0.06:
                            tm = 0.5 * (t0 + t1)
                            op_sill = float(fop.get("sill_m", 0.0))
                            op_top = op_sill + float(fop["height_m"])
                            if op_sill > 0.08:
                                seg_i += 1
                                entry_porch.append({
                                    "id": f"hip-upper-clad-{seg_i}-{f2_front['id']}",
                                    "name": "HIP Upper Wing Wood Cladding Sill",
                                    "floor_id": f2_st["id"],
                                    "center_m": [
                                        round(f2_sx + f2_ux * tm + nx * clad_out, 4),
                                        round(f2_sy + f2_uy * tm + ny * clad_out, 4),
                                    ],
                                    "angle_deg": round(math.degrees(math.atan2(f2_uy, f2_ux)), 3),
                                    "width_m": round(t1 - t0, 4),
                                    "depth_m": clad_thick,
                                    "z_bottom_m": f2_z0,
                                    "height_m": round(min(op_sill - 0.02, f2_h), 4),
                                    "style_key": "door_leaf",
                                })
                            if f2_h - op_top > 0.08:
                                seg_i += 1
                                entry_porch.append({
                                    "id": f"hip-upper-clad-{seg_i}-{f2_front['id']}",
                                    "name": "HIP Upper Wing Wood Cladding Head",
                                    "floor_id": f2_st["id"],
                                    "center_m": [
                                        round(f2_sx + f2_ux * tm + nx * clad_out, 4),
                                        round(f2_sy + f2_uy * tm + ny * clad_out, 4),
                                    ],
                                    "angle_deg": round(math.degrees(math.atan2(f2_uy, f2_ux)), 3),
                                    "width_m": round(t1 - t0, 4),
                                    "depth_m": clad_thick,
                                    "z_bottom_m": round(f2_z0 + op_top + 0.02, 4),
                                    "height_m": round(f2_h - op_top - 0.02, 4),
                                    "style_key": "door_leaf",
                                })
                        cur_t = max(cur_t, t1)
                    if f2_end - cur_t > 0.06:
                        seg_i += 1
                        tm = 0.5 * (cur_t + f2_end)
                        entry_porch.append({
                            "id": f"hip-upper-clad-{seg_i}-{f2_front['id']}",
                            "name": "HIP Upper Wing Wood Cladding",
                            "floor_id": f2_st["id"],
                            "center_m": [
                                round(f2_sx + f2_ux * tm + nx * clad_out, 4),
                                round(f2_sy + f2_uy * tm + ny * clad_out, 4),
                            ],
                            "angle_deg": round(math.degrees(math.atan2(f2_uy, f2_ux)), 3),
                            "width_m": round(f2_end - cur_t, 4),
                            "depth_m": clad_thick,
                            "z_bottom_m": f2_z0,
                            "height_m": f2_h,
                            "style_key": "door_leaf",
                        })
            break
        porch_w = round(max(float(op["width_m"]) + 1.00, 2.00), 4)
        porch_d = 1.10
        if entry_rule:
            slab_bottom, _, step_heights = _entry_levels(entry_rule, g_elev, 0.0, 0.0)
        else:  # An older Run keeps its single step.
            slab_bottom, step_heights = round(g_elev - 0.15, 4), [0.08]
        out_off = wt / 2.0 + porch_d / 2.0
        px = round(cx + nx * out_off, 4)
        py = round(cy + ny * out_off, 4)
        # Porch landing platform
        entry_porch.append({
            "id": f"porch-slab-{op['id']}",
            "name": "Entry Porch Slab",
            "floor_id": ground_storey["id"],
            "center_m": [px, py],
            "angle_deg": op["angle_deg"],
            "width_m": porch_w,
            "depth_m": porch_d,
            "z_bottom_m": slab_bottom,
            "height_m": round(g_elev - slab_bottom, 4),
            "style_key": "concrete",
        })
        # Entry steps in front of the porch.
        step_d = TREAD_M if entry_rule else 0.32
        for step_i, step_h in enumerate(step_heights, start=1):
            step_off = wt / 2.0 + porch_d + (step_i - 0.5) * step_d
            entry_porch.append({
                "id": f"porch-step-{step_i}-{op['id']}" if entry_rule else f"porch-step-{op['id']}",
                "name": f"Entry Porch Step {step_i}" if entry_rule else "Entry Porch Step",
                "floor_id": ground_storey["id"],
                "center_m": [round(cx + nx * step_off, 4), round(cy + ny * step_off, 4)],
                "angle_deg": op["angle_deg"],
                "width_m": round(porch_w - 0.20, 4),
                "depth_m": step_d,
                "z_bottom_m": slab_bottom,
                "height_m": step_h,
                "style_key": "stair",
            })
        # Cantilevered Entry Canopy above door
        canopy_d = 1.15
        canopy_off = wt / 2.0 + canopy_d / 2.0
        canopy_z = round(min(g_elev + float(host_w["height_m"]) - 0.12, g_elev + float(op["height_m"]) + 0.18), 4)
        entry_porch.append({
            "id": f"porch-canopy-{op['id']}",
            "name": "Entry Canopy",
            "floor_id": ground_storey["id"],
            "center_m": [round(cx + nx * canopy_off, 4), round(cy + ny * canopy_off, 4)],
            "angle_deg": op["angle_deg"],
            "width_m": round(porch_w + 0.20, 4),
            "depth_m": canopy_d,
            "z_bottom_m": canopy_z,
            "height_m": 0.09,
            "style_key": "frame",
        })
        break

    # ── 13. Gable / Mono-Pitch End Closure Walls ──────────────────────────
    gable_walls = build_gable_closure_walls(raw_roof_planes, roof_planes, storey_by_id, top_storey)

    rooms = arch.get("rooms") or []
    boundaries_by_room: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for bnd in arch.get("boundaries") or []:
        boundaries_by_room[str(bnd.get("room_id") or "")].append(bnd)

    ceilings = _compile_room_ceilings(input_snapshot, rooms, boundaries_by_room, storeys, spec_id)
    roof_hosts = {c["beam_id"] for c in ceilings or [] if c.get("beam_id")} - {b["id"] for b in beams}
    if ceilings is None:
        # Historical snapshots without finish sources retain their roof closure.
        ceilings = [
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
            for sl in slabs if sl["floor_number"] == top_storey["floor_number"]
        ]

    # ── 15. Room Volumes (IfcSpace with Thai/English labels & area) ───────
    insulation = []
    panels: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ceiling in ceilings:
        if ceiling.get("part") != "return":
            panels[ceiling.get("finish_id", ceiling["id"])].append(ceiling)
    architecture = input_snapshot.get("architecture")
    insulation_regions = architecture.get("above_ceiling_insulation", []) if isinstance(architecture, dict) else []
    for region in insulation_regions:
        boards = panels.get(region["finish_id"], [])
        if (not boards or any(region["room_id"] != board["room_id"] for board in boards)
                or abs(region["net_area_m2"] - sum(board["area_m2"] for board in boards)) > 1e-6):
            raise ValueError("Insulation region disagrees with its frozen ceiling and room")
        thickness_m = float(region["thickness_mm"]) / 1000
        for index, board in enumerate(boards):
            insulation.append({
                **board, "id": region["id"] if not index else f"{region['id']}:{index}",
                "material_ref": region["catalog_code"],
                "name": f"Above-ceiling insulation · {region['room_name']}", "thickness_m": thickness_m,
                "z_top_m": board["z_top_m"] + thickness_m,
            })

    spaces: list[dict[str, Any]] = []
    for rm in rooms:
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

    # ── 15b. Canonical Presentation Furniture (shared WCS with CAD A-FIXT & PDF; non-BOQ) ──
    furniture: list[dict[str, Any]] = []
    # Build door sweeps + cased_opening/stair passage clearances in meters per floor (P-05)
    clearance_by_floor: dict[str, list[Any]] = defaultdict(list)
    window_clearance_by_floor: dict[str, list[Any]] = defaultdict(list)
    for op in openings:
        angle = math.radians(op["angle_deg"])
        direction = (math.cos(angle), math.sin(angle))
        center = tuple(op["center_m"])
        clearance = furniture_opening_clearance(
            op["opening_type"], op["opening_subtype"], center, op["width_m"],
            direction, op["swing_side"], op["swing_direction"],
            host_thickness_m=op["wall_thickness_m"], sill_height_m=op["sill_m"],
        )
        if clearance is not None:
            zones = window_clearance_by_floor if op["opening_type"] == "window" else clearance_by_floor
            zones[op["floor_id"]].append(clearance)
        if op["opening_type"] == "door" and op["host_wall_id"] and op["width_m"] > 0:
            clearance_by_floor[op["floor_id"]].append(
                opening_approach_zone(center, op["width_m"], direction, op["wall_thickness_m"])
            )
    layout_rows = read_layout(input_snapshot.get("sanitary_layout"), design_run_id, sanitary_calc)
    fixtures_by_room: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in layout_rows:
        fixtures_by_room[row["room_id"]].append(row)
    if set(fixtures_by_room) - {sp["room_id"] for sp in spaces}:
        raise ValueError("Sanitary layout names a room outside this model")
    for sp in spaces:
        poly_xy = sp["polygon_m"]
        xs = [p[0] for p in poly_xy]
        ys = [p[1] for p in poly_xy]
        rx, ry = min(xs), min(ys)
        rw, rd = max(xs) - rx, max(ys) - ry
        pieces = build_room_furniture_layout(
            room_id=sp["room_id"],
            room_type=sp["room_type"],
            x_m=rx,
            y_m=ry,
            width_m=rw,
            depth_m=rd,
            door_sweeps_m=clearance_by_floor.get(sp["floor_id"], ()),
            low_window_clearances_m=window_clearance_by_floor.get(sp["floor_id"], ()),
            fixtures=fixtures_by_room.get(sp["room_id"], ()),
            columns_m=[
                box(col["x_m"] - col["width_m"] / 2, col["y_m"] - col["depth_m"] / 2,
                    col["x_m"] + col["width_m"] / 2, col["y_m"] + col["depth_m"] / 2)
                for col in columns if col["floor_number"] == sp["floor_number"]
            ],
        )
        for piece in pieces:
            if not piece.emit_in_3d:
                continue
            furniture.append({
                "id": piece.item_id,
                "room_id": piece.room_id,
                "room_type": piece.room_type,
                "floor_id": sp["floor_id"],
                "floor_number": sp["floor_number"],
                "category": piece.category,
                "name": piece.name,
                "x_m": piece.x_m,
                "y_m": piece.y_m,
                "width_m": piece.width_m,
                "depth_m": piece.depth_m,
                "z_bottom_m": round(sp["z_bottom_m"] + piece.z_base_m, 4),
                "height_m": piece.height_m,
                "style_key": piece.style_key,
                "shape": piece.shape,
                **({"fixture_id": piece.fixture_id, "tag": piece.tag, "shape_status": piece.shape_status}
                   if piece.fixture_id else {}),
            })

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
            "z_top_m": (float(entry_rule["ground_level_m"]) if entry_rule else
                        round(ground_storey["elevation_m"] - ground_storey["slab_thickness_m"], 4)),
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

    if electrical_devices or sanitary_calc or sanitary_routes:
        for field, expected in (("design_run_id", design_run_id), ("spec_id", spec_id)):
            if arch.get(field) is not None and str(arch[field]) != expected:
                raise ValueError(f"Coordination {field} lineage mismatch")
    coordination: list[dict[str, Any]] = []
    for item in sorted(electrical_devices or [], key=lambda row: row["id"]):
        if item["floor_id"] not in storey_by_id:
            raise ValueError(f"Electrical equipment {item['id']} has no source storey.")
        coordinates = [item["x_m"], item["y_m"]]
        if item["mounting_height_m"] is not None:
            coordinates.append(item["mounting_height_m"])
        if not all(type(value) in (int, float) and math.isfinite(value) for value in coordinates):
            raise ValueError(f"Electrical equipment {item['id']} has an invalid source position.")
        coordination.append(dict(item))

    sanitary = sanitary_coordination(arch, design_run_id, spec_id, sanitary_calc, sanitary_routes)
    hot_water = (sanitary_calc or {}).get("hot_water_study")
    if sanitary and hot_water:
        if hot_water["design_run_id"] != design_run_id:
            raise ValueError("Hot-water study belongs to another run")
        # Draft routes for the viewer only. They stay out of the IFC, the BOQ and the measured pipe register.
        drawn = {name: row["routes"] for name, row in hot_water["arrangements"].items() if row["routes"]}
        if drawn:
            sanitary["hot_water"] = drawn
    bodies = {row["fixture_id"]: row for row in layout_rows}
    for device in (sanitary or {}).get("fixtures", []):
        body = bodies.get(device["id"])
        if body:
            # The viewer shows these beside a picked fixture. Levels use the finished floor of the storey.
            base = storey_by_id[device["floor_id"]]["elevation_m"]
            device.update(
                tag=body["tag"], model=body["model"], shape_status=body["shape_status"], ports_m=body["ports_m"],
                clearances=body["check"],
                body_m=[*body["body_m"][:2], round(base + body["bottom_mm"] / 1000, 4),
                        *body["body_m"][2:], round(base + body["top_mm"] / 1000, 4)])
    scene: dict[str, Any] = {
        "schema": "scaffold.bim_3d_scene/1",
        **({"parking_side": "right" if pilot_cfg["mirror_x"] else "left",
            "archetype_id": pilot_archetype}
           if isinstance(pilot_cfg, dict) and has_template(pilot_cfg)
           and isinstance(pilot_cfg.get("mirror_x"), bool) else {}),
        **({"sanitary": sanitary} if sanitary else {}),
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
        "lintels": lintel_members(arch),
        # A ceiling box under the roof names its beam by an ID of its own. The ring beam repeats its floor beam's ID.
        "ceiling_roof_beams": [{"id": b["id"], "code": b["beam_code"]}
                               for b in (roof_beam_bodies(arch) if roof_hosts else []) if b["id"] in roof_hosts],
        "king_posts": king_posts,
        "foundations": foundations,
        "piles": piles,
        "roof_planes": roof_planes,
        "roof_ridges": roof_ridges,
        "roof_fascia": roof_fascia,
        "roof_soffit": roof_soffit,
        "parapet_walls": parapet_walls,
        "storey_trim_bands": storey_trim_bands,
        "entry_porch": entry_porch,
        **({"ground_level_m": float(entry_rule["ground_level_m"])} if entry_rule else {}),
        "gable_walls": gable_walls,
        "stairs": stairs,
        **({"guards": edge_guards} if edge_guards else {}),
        "ceilings": ceilings,
        **({"insulation": insulation} if insulation else {}),
        "spaces": spaces,
        "furniture": furniture,
        **({"electrical_devices": coordination} if coordination else {}),
        "site_pad": site_pad,
        **({"civil_takeoff_summary": takeoff_summary} if takeoff_summary else {}),
    }
    from .communication_routes import bind_communication
    from .cooling_routes import bind_cooling
    from .coordination_routes import bind_routes

    bind_routes(scene, sanitary_calc, electrical_routes)
    bind_cooling(scene, cooling)
    bind_communication(scene, communication)
    if surge:
        scene["surge_protection"] = surge
    if arch.get("roof_draft_design_basis") or arch.get("hip_drainage_rule"):
        from .roof_details import roof_details

        rain_profile = input_snapshot.get("rain_pipe_dimension_profile")
        scene["roof_details"] = roof_details(arch, rain_profile=rain_profile)
        if rain_profile is not None:
            scene["rain_pipe_dimension_profile"] = rain_profile
    if input_snapshot.get("pipe_dimension_profile"):
        from app.services.calculators.pipe_dimensions import PROFILE, pipe_size

        if input_snapshot["pipe_dimension_profile"] != PROFILE:
            raise ValueError(f"Unknown pipe series in run {design_run_id}")
        scene["pipe_dimension_profile"] = PROFILE
        scene["supply_main_nominal_mm"] = input_snapshot["supply_main_nominal_mm"]
        for pipe in (sanitary or {}).get("pipes", []):
            size = pipe_size(pipe["material"], pipe["dn_mm"])
            pipe.update(outer_diameter_mm=size.outside_mm, dimension_source=size.source, price_code=size.price_code)
    if input_snapshot.get("sanitary_route_design_version"):
        scene["sanitary_route_design_version"] = input_snapshot["sanitary_route_design_version"]
    if sanitary:
        scene["pipe_axis_review"] = screen_pipe_axes(scene, service_panel)
        if input_snapshot.get("sanitary_route_design_version") and sanitary["pipes"] and not sanitary["missing_z"]:
            from .pipe_route_review import review_routes

            if service_panel:
                scene["pipe_route_panel"] = {k: service_panel.get(k) for k in ("panel_id", "placement_review")}
            scene["pipe_route_review"] = review_routes(scene, service_panel)
            if (input_snapshot.get("brief_parking_clearance") or {}).get("vehicle_route"):
                from app.services.calculators.clearance_geometry import installed_vehicle_clearance

                scene["vehicle_clearance"] = installed_vehicle_clearance(
                    arch, scene, exposed_light=input_snapshot["brief_parking_clearance"].get("luminaire_envelope"),
                    accessory_radius_mm=input_snapshot["brief_parking_clearance"].get("pipe_accessory_reservation_mm"),
                    plate_spec=input_snapshot["brief_parking_clearance"].get("wall_plate_reservation"),
                )
        elif input_snapshot.get("pilot_pipe_study_version") and sanitary_routes:
            from .pilot_pipe_study import VERSION, pilot_pipe_study

            if input_snapshot["pilot_pipe_study_version"] != VERSION:
                raise ValueError("Unknown pipe study revision")
            if not sanitary.get("elevation_evidence"):
                raise ValueError("Pipe study requires frozen elevation provenance")
            scene["pipe_axis_study"] = pilot_pipe_study(scene, sanitary_routes, service_panel)
    return scene
