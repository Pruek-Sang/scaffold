"""One list of the stairs of a Run and their parts, for the sheets, the 3D view and the assumptions document.

An internal stair is ST1, ST2 and so on in the order of its shafts, the same code that Civil V2 and BOQ-CONC use.
The steps before an entry door are EN1, EN2 and so on. Every part keeps the ID that the model and IFC already carry.
"""
from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import Any

from app.services.calculators.entry_stair import FLUSH_M

Row = dict[str, Any]


def entry_stairs(scene: Mapping[str, Any] | None) -> list[Row]:
    """The entry platforms and steps that the 3D model holds, with the real levels. Lengths are in metres."""
    parts = {str(p["id"]): p for p in (scene or {}).get("entry_porch") or ()}
    doors = {str(o["id"]): o for o in (scene or {}).get("openings") or ()}
    floors = {str(s["id"]): float(s["elevation_m"]) for s in (scene or {}).get("storeys") or ()}
    rows: list[Row] = []
    for key, slab in parts.items():
        if not key.startswith("porch-slab-"):
            continue
        opening_id, code = key.removeprefix("porch-slab-"), f"EN{len(rows) + 1}"
        found = sorted((int(m[1]), part) for name, part in parts.items()
                       if (m := re.fullmatch(rf"porch-step-(\d+)-{re.escape(opening_id)}", name)))
        platform = round(float(slab["z_bottom_m"]) + float(slab["height_m"]), 4)
        ground = float((scene or {}).get("ground_level_m") or 0.0)
        # Steps are listed from the platform outwards.
        tops = [round(float(p["z_bottom_m"]) + float(p["height_m"]), 4) for _, p in found]
        climb = [ground, *reversed(tops), platform]
        rises = [round(b - a, 4) for a, b in zip(climb, climb[1:])]
        if platform - ground <= FLUSH_M:
            rises = []
        width, depth = float(slab["width_m"]), float(slab["depth_m"])
        cx, cy = map(float, slab["center_m"])
        door = doors.get(opening_id)
        # Outward is the side of the platform away from its door. Right is what a person facing the door sees.
        angle = math.radians(float(slab["angle_deg"]))
        nx, ny = -math.sin(angle), math.cos(angle)
        beyond = door["center_m"] if door else [cx + nx, cy + ny]
        if (cx - beyond[0]) * nx + (cy - beyond[1]) * ny < 0:
            nx, ny = -nx, -ny
        rx, ry, run = -ny, nx, depth / 2 + sum(float(p["depth_m"]) for _, p in found)
        rows.append({
            "code": code, "kind": "entry", "opening_id": opening_id, "floor_id": str(slab["floor_id"]),
            "door_width_m": float(door["width_m"]) if door else None,
            "door_offset_m": (round((door["center_m"][0] - cx) * rx + (door["center_m"][1] - cy) * ry + width / 2, 4)
                              if door else None),
            "outline_m": [[round(cx + side * width / 2 * rx + out * nx, 4), round(cy + side * width / 2 * ry + out * ny, 4)]
                          for side, out in ((-1, -depth / 2), (1, -depth / 2), (1, run), (-1, run))],
            "ground_m": ground, "platform_m": platform, "floor_m": floors.get(str(slab["floor_id"]), platform),
            "riser_count": len(rises), "rises_m": rises, "width_m": width,
            "platform_depth_m": depth, "center_m": list(slab["center_m"]),
            "angle_deg": float(slab["angle_deg"]),
            "steps": [{"code": f"{code}-STEP-{n}", "source_id": str(p["id"]), "top_m": top,
                       "depth_m": float(p["depth_m"]), "center_m": list(p["center_m"])}
                      for (n, p), top in zip(found, tops)],
            "concrete_m3": round(sum(float(p["width_m"]) * float(p["depth_m"]) * float(p["height_m"])
                                     for p in (slab, *(p for _, p in found))), 4),
            "components": [{"code": f"{code}-PLATFORM", "kind": "platform", "source_id": key},
                           *({"code": f"{code}-STEP-{n}", "kind": "step", "source_id": str(p["id"])} for n, p in found)],
        })
    return rows


def internal_stairs(geometry: Mapping[str, Any]) -> list[Row]:
    """The solved stairs between floors, with a code for each flight, landing, tread and the opening above."""
    rows: list[Row] = []
    for number, shaft in enumerate((geometry.get("ancillary_geometry") or {}).get("stair_shafts") or (), 1):
        stair = (shaft.get("properties") or {}).get("stair_geometry")
        if not (stair and stair.get("flights")):
            continue
        code, key = f"ST{number}", str(shaft["id"])
        parts: list[Row] = []
        for flight in stair["flights"]:
            parts.append({"code": f"{code}-{flight['id']}", "kind": "flight", "source_id": f"{key}:{flight['id']}"})
            for rail in ("rail", "rail-inner"):
                parts.append({"code": f"{code}-{flight['id']}-{rail.upper()}", "kind": "rail",
                              "source_id": f"{key}:{flight['id']}:{rail}"})
        parts += [{"code": f"{code}-{landing['id']}", "kind": "landing", "source_id": f"{key}:{landing['id']}"}
                  for landing in stair.get("landings") or ()]
        rows.append({
            "code": code, "kind": "internal", "shaft_id": key, "floor_id": str(shaft.get("floor_id") or ""),
            "floors": [int(shaft.get("bottom_floor_number") or 1), int(shaft.get("top_floor_number") or 2)],
            "riser_count": int(stair["riser_count"]), "rise_mm": float(stair["rise_mm"]),
            "going_mm": float(stair["net_going_mm"]), "components": parts,
        })
    return rows


def stair_part_codes(geometry: Mapping[str, Any], scene: Mapping[str, Any] | None = None) -> dict[str, str]:
    """Printed code for each stair part of the 3D model."""
    return {part["source_id"]: part["code"]
            for row in (*internal_stairs(geometry), *entry_stairs(scene)) for part in row["components"]}
