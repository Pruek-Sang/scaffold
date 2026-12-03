"""Lapin Parametric Intent JSON & Bundled ZIP Exporter.

Emits `LAPIN-INTENT.json` containing ordered centerline/grid parametric commands
compatible with Lapin's `Lapin.Host` WebSocket JSON-RPC & `lapin-mcp.mjs`, so
walls, openings, columns, beams, slabs, and footings instantiate as native
editable elements in Lapin 3D (preserving undo history & non-Pset intent containers).
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from typing import Any

from app.services.bim_lapin.ifc4_writer import render_ifc4_step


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
                    "code": op["code"],
                    "center_m": op["center_m"],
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
            "beams": len(scene["beams"]),
            "foundations": len(scene["foundations"]),
            "piles": len(scene["piles"]),
            "roof_planes": len(scene["roof_planes"]),
            "commands_total": len(commands),
        },
        "commands": commands,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    payload["intent_sha256"] = hashlib.sha256(raw).hexdigest()
    return payload


def build_lapin_package_zip(scene: dict[str, Any]) -> bytes:
    """Create a deterministic ZIP bundle containing BIM-MODEL.ifc, LAPIN-INTENT.json, and README-LAPIN.md."""
    ifc_bytes = render_ifc4_step(scene).encode("utf-8")
    intent_payload = build_lapin_intent_payload(scene)
    intent_bytes = (json.dumps(intent_payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")

    lin = scene["lineage"]
    counts = intent_payload["counts"]
    readme_text = (
        f"# SCAFFOLD -> Lapin 3D BIM Package ({lin['project_code']})\n\n"
        f"- **DesignRun ID**: `{lin['design_run_id']}`\n"
        f"- **Civil Method**: `{lin['civil_method_version']}`\n"
        f"- **Elements**: {counts['storeys']} storeys, {counts['grids']} grids, "
        f"{counts['walls']} walls, {counts['openings']} doors/windows, {counts['slabs']} slabs, "
        f"{counts['columns']} columns, {counts['beams']} beams, {counts['foundations']} footings/caps, "
        f"{counts['roof_planes']} roof planes.\n\n"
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
            info = zipfile.ZipInfo(fname, date_time=(2026, 12, 3, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data)
    return buf.getvalue()
