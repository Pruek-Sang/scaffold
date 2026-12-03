"""Compile a frozen DesignRun snapshot into a right-handed SI 3D BIM scene graph.

Preserves exact World Coordinate System (WCS) parity (< 0.1 mm) with FLR-PLAN-DXF.
Automatically uses Civil Level 2 multi-storey structural geometry (columns_v2,
beams_v2, foundations_v2) when present, falling back gracefully to legacy V1 geometry.
"""

from __future__ import annotations

import math
from typing import Any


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

    # ── 3. Walls (centerline axis + thickness + height) ───────────────────
    walls: list[dict[str, Any]] = []
    wall_by_id: dict[str, dict[str, Any]] = {}
    for w in arch.get("walls") or []:
        fid = str(w.get("floor_id") or ground_storey["id"])
        st = storey_by_id.get(fid, ground_storey)
        x1, y1 = round(float(w["start_x_m"]), 4), round(float(w["start_y_m"]), 4)
        x2, y2 = round(float(w["end_x_m"]), 4), round(float(w["end_y_m"]), 4)
        length = math.hypot(x2 - x1, y2 - y1)
        if length <= 1e-4:
            continue
        row = {
            "id": str(w["id"]),
            "floor_id": fid,
            "floor_number": st["floor_number"],
            "start_m": [x1, y1],
            "end_m": [x2, y2],
            "length_m": round(length, 4),
            "thickness_m": round(float(w.get("thickness_m", 0.15)), 4),
            "height_m": round(float(w.get("height_m", 2.80)), 4),
            "z_bottom_m": st["elevation_m"],
            "wall_type_code": str(w.get("wall_type_code") or "wall_brick_100"),
            "is_exterior": bool(w.get("is_exterior", False)),
        }
        walls.append(row)
        wall_by_id[row["id"]] = row

    # ── 4. Doors & Windows (hosted openings) ──────────────────────────────
    openings: list[dict[str, Any]] = []
    for op in arch.get("openings") or []:
        wid = str(op.get("wall_segment_id") or "")
        host_w = wall_by_id.get(wid)
        fid = str(op.get("floor_id") or (host_w["floor_id"] if host_w else ground_storey["id"]))
        st = storey_by_id.get(fid, ground_storey)
        otype = str(op.get("opening_type") or "door").lower()
        width_m = round(float(op.get("width_m", 0.90 if "door" in otype else 1.20)), 4)
        height_m = round(float(op.get("height_m", 2.05 if "door" in otype else 1.10)), 4)
        sill_m = round(float(op.get("sill_height_m", 0.0 if "door" in otype else 0.90)), 4)

        # Compute world center XY along host wall when offset is given
        offset_m = float(op.get("offset_along_wall_m", 0.0))
        if host_w is not None:
            sx, sy = host_w["start_m"]
            ex, ey = host_w["end_m"]
            ux = (ex - sx) / host_w["length_m"]
            uy = (ey - sy) / host_w["length_m"]
            cx = round(sx + ux * offset_m, 4)
            cy = round(sy + uy * offset_m, 4)
            angle_deg = round(math.degrees(math.atan2(uy, ux)), 3)
            thick_m = host_w["thickness_m"]
        else:
            cx = round(float(op.get("x_m", 0.0)), 4)
            cy = round(float(op.get("y_m", 0.0)), 4)
            angle_deg = 0.0
            thick_m = 0.15

        openings.append(
            {
                "id": str(op["id"]),
                "host_wall_id": wid or None,
                "floor_id": fid,
                "floor_number": st["floor_number"],
                "opening_type": "window" if "win" in otype else "door",
                "code": str(op.get("opening_code") or op.get("code") or ("W1" if "win" in otype else "D1")),
                "center_m": [cx, cy],
                "offset_along_wall_m": round(offset_m, 4),
                "angle_deg": angle_deg,
                "width_m": width_m,
                "height_m": height_m,
                "sill_m": sill_m,
                "z_bottom_m": round(st["elevation_m"] + sill_m, 4),
                "wall_thickness_m": thick_m,
            }
        )

    # ── 5. Floor Slabs (from floor_plate_source exterior + stair void holes) ──
    slabs: list[dict[str, Any]] = []
    for fl in floors_raw:
        fid = str(fl["id"])
        st = storey_by_id[fid]
        fps = fl.get("floor_plate_source")
        regions = fps.get("regions", []) if isinstance(fps, dict) else []
        if regions:
            for r_idx, reg in enumerate(regions, start=1):
                ext = [[round(float(p[0]), 4), round(float(p[1]), 4)] for p in reg.get("exterior_m", [])]
                holes = [
                    [[round(float(p[0]), 4), round(float(p[1]), 4)] for p in ring]
                    for ring in reg.get("holes_m", [])
                ]
                if len(ext) >= 3:
                    slabs.append(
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
            # Fallback bounding rectangle from floor rooms/walls
            pts_x = [w["start_m"][0] for w in walls if w["floor_id"] == fid] + [
                w["end_m"][0] for w in walls if w["floor_id"] == fid
            ]
            pts_y = [w["start_m"][1] for w in walls if w["floor_id"] == fid] + [
                w["end_m"][1] for w in walls if w["floor_id"] == fid
            ]
            if pts_x and pts_y:
                x1, x2, y1, y2 = min(pts_x), max(pts_x), min(pts_y), max(pts_y)
                slabs.append(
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

    # ── 6. Multi-storey Columns (prefer Civil V2) ─────────────────────────
    raw_cols = anc.get("columns_v2") or anc.get("columns") or []
    columns: list[dict[str, Any]] = []
    for col in raw_cols:
        fid = str(col.get("floor_id") or ground_storey["id"])
        st = storey_by_id.get(fid, ground_storey)
        columns.append(
            {
                "id": str(col["id"]),
                "label": str(col.get("column_label") or "C1"),
                "floor_id": fid,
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

    # ── 7. Beams (Grade beams + Floor 2 structural beams; prefer Civil V2) ─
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
                "floor_id": fid,
                "floor_number": fl_num,
                "start_m": [x1, y1],
                "end_m": [x2, y2],
                "length_m": round(length, 4),
                "width_m": round(float(b.get("width_m", 0.20)), 4),
                "depth_m": round(float(b.get("depth_m", 0.40)), 4),
                "top_z_m": top_z,
            }
        )

    # ── 8. Foundations (Isolated / Combined / Pile Cap + Piles) ───────────
    raw_fnds = anc.get("foundations_v2") or anc.get("footings") or []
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
        top_z = round(ground_storey["elevation_m"] - ground_storey["slab_thickness_m"] - 0.50, 4)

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
            }
        )
        if ftype == "pile_cap":
            pile_dia_m = round(float(fnd.get("pile_diameter_mm", 220.0)) / 1000.0, 4)
            for p_i, (px, py) in enumerate(fnd.get("pile_coordinates_local_m") or [[0.0, 0.0]], start=1):
                piles.append(
                    {
                        "id": f"pile-{code}-{p_i}",
                        "cap_code": code,
                        "x_m": round(cx + float(px), 4),
                        "y_m": round(cy + float(py), 4),
                        "top_z_m": round(top_z - d_m + 0.10, 4),
                        "length_m": 6.0,  # Preliminary visual embedment length (soil log required)
                        "diameter_m": pile_dia_m,
                    }
                )

    # ── 9. Roof Planes ────────────────────────────────────────────────────
    roof_z = round(top_storey["elevation_m"] + top_storey["storey_height_m"], 4)
    roof_planes: list[dict[str, Any]] = []
    for rp_idx, rp in enumerate(anc.get("roof_planes") or [], start=1):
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
                        "eave_z_m": min(point[2] for point in points),
                        "pitch_deg": round(float(rp["slope_deg"]), 2),
                        "thickness_m": 0.12,
                        "polygon_m": [point[:2] for point in points],
                        "vertices_wcs_m": points,
                        "normal": face["normal"],
                        "source_status": solved.get("source_status", "derived_preliminary"),
                    }
                )
            continue
        # Extract roof boundary polygon if available, else fallback to top slab footprint
        verts = rp.get("boundary_vertices") or []
        poly = [[round(float(v["x_m"]), 4), round(float(v["y_m"]), 4)] for v in verts if "x_m" in v]
        if len(poly) >= 3:
            roof_planes.append(
                {
                    "id": str(rp.get("id") or f"roof-{rp_idx}"),
                    "name": f"Roof Plane {rp_idx}",
                    "eave_z_m": round(float(rp.get("eave_elevation_m", roof_z)), 4),
                    "pitch_deg": round(float(rp.get("slope_deg", 15.0)), 2),
                    "thickness_m": 0.12,
                    "polygon_m": poly,
                    "source_status": "preliminary_envelope",
                }
            )
    if not roof_planes and slabs:
        # Clean fallback roof slab cap matching top storey outer envelope with 0.60 m overhang
        top_slab = max(slabs, key=lambda s: s["floor_number"])
        xs = [p[0] for p in top_slab["exterior_m"]]
        ys = [p[1] for p in top_slab["exterior_m"]]
        ov = 0.60
        roof_planes.append(
            {
                "id": "roof-envelope-1",
                "name": "Preliminary Roof Envelope",
                "eave_z_m": roof_z,
                "pitch_deg": 15.0,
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

    civil_v2 = (civil_calc or {}).get("civil_v2") if isinstance(civil_calc, dict) else None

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
        "beams": beams,
        "foundations": foundations,
        "piles": piles,
        "roof_planes": roof_planes,
    }
