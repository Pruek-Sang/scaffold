"""Lapin Parametric Intent JSON & Bundled ZIP Exporter.

Emits `LAPIN-INTENT.json` containing ordered centerline/grid parametric commands
compatible with Lapin's `Lapin.Host` WebSocket JSON-RPC & `lapin-mcp.mjs`, so
walls, openings, columns, pedestals, beams, roof tie beams, king posts, slabs,
stairs, ceilings, spaces, footings, and roofs instantiate as native editable
elements in Lapin 3D (preserving undo history & non-Pset intent containers).
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from datetime import datetime
from typing import Any

from app.services.bim_lapin.ifc4_writer import ifc_source_utc, render_ifc4_step


def build_lapin_intent_payload(scene: dict[str, Any]) -> dict[str, Any]:
    """Convert the 3D scene graph into an ordered Lapin parametric command recipe."""
    commands: list[dict[str, Any]] = []

    for st in scene["storeys"]:
        commands.append(
            {
                "op": "create_storey",
                "id": st["id"],
                "params": {
                    "name": st["name"],
                    "floor_number": st["floor_number"],
                    "elevation_m": st["elevation_m"],
                    "height_m": st["storey_height_m"],
                },
            }
        )

    for g in scene["grids"]:
        commands.append(
            {
                "op": "create_grid_axis",
                "id": g["id"],
                "params": {
                    "label": g["axis_label"],
                    "direction": g["axis_direction"],
                    "position_m": g["position_m"],
                },
            }
        )

    for w in scene["walls"]:
        commands.append(
            {
                "op": "create_wall_by_axis",
                "id": w["id"],
                "params": {
                    "storey_id": w["floor_id"],
                    "start_m": w["start_m"],
                    "end_m": w["end_m"],
                    "thickness_m": w["thickness_m"],
                    "height_m": w["height_m"],
                    "type_code": w["wall_type_code"],
                    "is_exterior": w["is_exterior"],
                },
            }
        )

    for op in scene["openings"]:
        commands.append(
            {
                "op": "place_opening",
                "id": op["id"],
                "params": {
                    "storey_id": op["floor_id"],
                    "host_wall_id": op["host_wall_id"],
                    "kind": op["opening_type"],
                    "subtype": op.get("opening_subtype") or "",
                    "swing_side": op.get("swing_side") or "",
                    "code": op["code"],
                    "center_m": op["center_m"],
                    "position_along_wall_m": op.get("position_along_wall_m", 0.0),
                    "offset_along_wall_m": op["offset_along_wall_m"],
                    "width_m": op["width_m"],
                    "height_m": op["height_m"],
                    "sill_m": op["sill_m"],
                },
            }
        )

    for sl in scene["slabs"]:
        commands.append(
            {
                "op": "create_slab_polygon",
                "id": sl["id"],
                "params": {
                    "storey_id": sl["floor_id"],
                    "name": sl["name"],
                    "z_top_m": sl["z_top_m"],
                    "thickness_m": sl["thickness_m"],
                    "exterior_m": sl["exterior_m"],
                    "holes_m": sl["holes_m"],
                },
            }
        )

    for col in scene["columns"]:
        commands.append(
            {
                "op": "create_column",
                "id": col["id"],
                "params": {
                    "storey_id": col["floor_id"],
                    "label": col["label"],
                    "grid_ref": col["grid_ref"],
                    "x_m": col["x_m"],
                    "y_m": col["y_m"],
                    "z_bottom_m": col["z_bottom_m"],
                    "height_m": col["height_m"],
                    "width_m": col["width_m"],
                    "depth_m": col["depth_m"],
                },
            }
        )

    for ped in scene.get("pedestals") or []:
        commands.append(
            {
                "op": "create_pedestal",
                "id": ped["id"],
                "params": {
                    "storey_id": ped["floor_id"],
                    "label": ped["label"],
                    "footing_code": ped["footing_code"],
                    "x_m": ped["x_m"],
                    "y_m": ped["y_m"],
                    "z_bottom_m": ped["z_bottom_m"],
                    "height_m": ped["height_m"],
                    "width_m": ped["width_m"],
                    "depth_m": ped["depth_m"],
                },
            }
        )

    for part in scene.get("lintels") or []:
        commands.append({"op": f"create_{part['kind']}", "id": part["id"], "params": {
            "storey_id": part["floor_id"],
            **{key: part[key] for key in ("code", "number", "opening_id", "start_m", "end_m", "z_bottom_m", "width_m",
                                          "height_m", "bars", "links")}}})

    for bm in scene["beams"]:
        commands.append(
            {
                "op": "create_beam",
                "id": bm["id"],
                "params": {
                    "storey_id": bm["floor_id"],
                    "code": bm["code"],
                    "start_m": bm["start_m"],
                    "end_m": bm["end_m"],
                    "top_z_m": bm["top_z_m"],
                    "width_m": bm["width_m"],
                    "depth_m": bm["depth_m"],
                },
            }
        )

    for rb in scene.get("roof_tie_beams") or []:
        commands.append(
            {
                "op": "create_roof_tie_beam",
                "id": rb["id"],
                "params": {
                    "storey_id": rb["floor_id"],
                    "code": rb["code"],
                    "start_m": rb["start_m"],
                    "end_m": rb["end_m"],
                    "top_z_m": rb["top_z_m"],
                    "width_m": rb["width_m"],
                    "depth_m": rb["depth_m"],
                },
            }
        )

    for kp in scene.get("king_posts") or []:
        commands.append(
            {
                "op": "create_king_post",
                "id": kp["id"],
                "params": {
                    "storey_id": kp["floor_id"],
                    "label": kp["label"],
                    "x_m": kp["x_m"],
                    "y_m": kp["y_m"],
                    "z_bottom_m": kp["z_bottom_m"],
                    "height_m": kp["height_m"],
                    "width_m": kp["width_m"],
                    "depth_m": kp["depth_m"],
                },
            }
        )

    for fnd in scene["foundations"]:
        commands.append(
            {
                "op": "create_footing",
                "id": fnd["id"],
                "params": {
                    "code": fnd["code"],
                    "foundation_type": fnd["foundation_type"],
                    "center_m": fnd["center_m"],
                    "width_m": fnd["width_m"],
                    "length_m": fnd["length_m"],
                    "depth_m": fnd["depth_m"],
                    "top_z_m": fnd["top_z_m"],
                },
            }
        )

    for rp in scene["roof_planes"]:
        commands.append(
            {
                "op": "create_roof_plane",
                "id": rp["id"],
                "params": {
                    "name": rp["name"],
                    "eave_z_m": rp["eave_z_m"],
                    "pitch_deg": rp["pitch_deg"],
                    "thickness_m": rp["thickness_m"],
                    "polygon_m": rp["polygon_m"],
                    "vertices_wcs_m": rp.get("vertices_wcs_m"),
                    "source_status": rp["source_status"],
                },
            }
        )

    for gw in scene.get("gable_walls") or []:
        commands.append(
            {
                "op": "create_gable_wall",
                "id": gw["id"],
                "params": {
                    "storey_id": gw["floor_id"],
                    "name": gw["name"],
                    "start_m": gw["start_m"],
                    "end_m": gw["end_m"],
                    "z_bottom_m": gw["z_bottom_m"],
                    "thickness_m": gw["thickness_m"],
                    "profile_sz_m": gw["profile_sz_m"],
                },
            }
        )

    for st_obj in scene.get("stairs") or []:
        commands.append(
            {
                "op": "create_stair",
                "id": st_obj["id"],
                "params": {
                    "storey_id": st_obj["floor_id"],
                    "name": st_obj["name"],
                    "flight_count": len(st_obj.get("flights") or []),
                    "landing_count": len(st_obj.get("landings") or []),
                },
            }
        )

    for cl in scene.get("ceilings") or []:
        commands.append(
            {
                "op": "create_ceiling",
                "id": cl["id"],
                "params": {
                    "storey_id": cl["floor_id"],
                    "name": cl["name"],
                    "z_top_m": cl["z_top_m"],
                    "thickness_m": cl["thickness_m"],
                    "exterior_m": cl["exterior_m"],
                    "holes_m": cl.get("holes_m") or [],
                    **{key: cl[key] for key in ("room_id", "material_ref", "area_m2") if key in cl},
                },
            }
        )

    payload: dict[str, Any] = {
        "schema": "scaffold.lapin_intent/1",
        "target_host": "Lapin (Ciuntuc-BIM-Studio/lapin — IFC4 + WebSocket JSON-RPC / lapin-mcp)",
        "direction": "one_way_scaffold_to_lapin",
        "units": "m",
        "lineage": scene["lineage"],
        "counts": {
            "storeys": len(scene["storeys"]),
            "grids": len(scene["grids"]),
            "walls": len(scene["walls"]),
            "openings": len(scene["openings"]),
            "slabs": len(scene["slabs"]),
            "columns": len(scene["columns"]),
            "pedestals": len(scene.get("pedestals") or []),
            "beams": len(scene["beams"]),
            "roof_tie_beams": len(scene.get("roof_tie_beams") or []),
            "king_posts": len(scene.get("king_posts") or []),
            "lintels": sum(p["kind"] != "lintel_post" for p in scene.get("lintels") or []),
            "lintel_posts": sum(p["kind"] == "lintel_post" for p in scene.get("lintels") or []),
            "foundations": len(scene["foundations"]),
            "piles": len(scene["piles"]),
            "roof_planes": len(scene["roof_planes"]),
            "gable_walls": len(scene.get("gable_walls") or []),
            "stairs": len(scene.get("stairs") or []),
            "ceilings": len(scene.get("ceilings") or []),
            "spaces": len(scene.get("spaces") or []),
            "commands_total": len(commands),
        },
        "commands": commands,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    payload["intent_sha256"] = hashlib.sha256(raw).hexdigest()
    return payload


def build_lapin_package_zip(scene: dict[str, Any], *, source_time: datetime | None = None) -> bytes:
    """Create a deterministic ZIP bundle containing BIM-MODEL.ifc, LAPIN-INTENT.json, and README-LAPIN.md."""
    stamp = ifc_source_utc(source_time)
    ifc_bytes = render_ifc4_step(scene, source_time=stamp).encode("utf-8")
    intent_payload = build_lapin_intent_payload(scene)
    intent_bytes = (json.dumps(intent_payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")

    lin = scene["lineage"]
    counts = intent_payload["counts"]
    readme_text = (
        f"# SCAFFOLD -> Lapin 3D BIM Package ({lin['project_code']})\n\n"
        f"- **DesignRun ID**: `{lin['design_run_id']}`\n"
        f"- **Civil Method**: `{lin['civil_method_version']}`\n"
        f"- **Elements**: {counts['storeys']} storeys, {counts['grids']} grids, "
        f"{counts['walls']} walls, {counts['openings']} doors/windows/openings, {counts['slabs']} slabs, "
        f"{counts['columns']} columns, {counts['pedestals']} pedestals, {counts['beams']} beams, "
        f"{counts['roof_tie_beams']} roof tie beams, {counts['king_posts']} king posts, "
        f"{counts['lintels']} lintels and sill beams, {counts['lintel_posts']} posts beside openings, "
        f"{counts['foundations']} footings/caps, {counts['piles']} piles, "
        f"{counts['roof_planes']} roof planes, {counts['gable_walls']} gable walls, "
        f"{counts['stairs']} stairs, {counts['ceilings']} ceilings, {counts['spaces']} spaces.\n\n"
        "## How to Open in Lapin\n"
        "1. **Direct 3D Inspection**: Open Lapin -> `File -> Import IFC` -> select `BIM-MODEL.ifc`.\n"
        "2. **Native Parametric Editing**: Feed `LAPIN-INTENT.json` into `Lapin.Host` WebSocket JSON-RPC "
        "or `scripts/lapin-mcp.mjs` to instantiate native editable centerlines, grids, slabs, and openings.\n"
    ).encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname, data in (
            ("BIM-MODEL.ifc", ifc_bytes),
            ("LAPIN-INTENT.json", intent_bytes),
            ("README-LAPIN.md", readme_text),
        ):
            info = zipfile.ZipInfo(fname)
            if stamp is not None and 1980 <= stamp.year <= 2107:
                info.date_time = (stamp.year, stamp.month, stamp.day, stamp.hour, stamp.minute, stamp.second)
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data)
    return buf.getvalue()
