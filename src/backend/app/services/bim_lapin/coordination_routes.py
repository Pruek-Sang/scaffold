"""Frozen site and electrical centre lines for the three BIM consumers. WCS metres only."""
from __future__ import annotations

import math
from itertools import pairwise
from typing import Any


def bind_routes(
    scene: dict[str, Any], sanitary: dict[str, Any] | None, conduits: list[dict[str, Any]] | None,
) -> None:
    """Keep site drafts separate from in-building takeoff, clearance checks and XY projections."""
    from app.services.sanitary_site_works import drafted_site_works

    register = (sanitary or {}).get("route_measurements") or {}
    works = drafted_site_works(register)
    if not (works or conduits):
        return
    storeys = sorted(scene["storeys"], key=lambda floor: floor["elevation_m"])
    if conduits and not scene.get("electrical_devices"):
        raise ValueError("Conduit routes require the electrical device register")
    if works and (not works.get("model_hash") or works["model_hash"] != (scene.get("sanitary") or {}).get("model_hash")):
        raise ValueError("Site routes require the matching sanitary register")
    seen: set[str] = set()

    def bind(row: dict[str, Any], site: bool) -> dict[str, Any]:
        uid = row["id"]
        points = row["points"]
        if (not uid or uid in seen or not row["from"] or not row["to"] or len(points) < 2
                or any(len(point) != 3 or not all(type(v) in (float, int) and math.isfinite(v)
                                                  for v in point) for point in points)):
            raise ValueError(f"Invalid or duplicate coordination route {uid}")
        seen.add(uid)
        lengths = [math.dist(a, b) for a, b in pairwise(points)]
        for size in (row["dn_mm"], row["length_m"]):
            if type(size) not in (float, int) or not math.isfinite(size) or size <= 0:
                raise ValueError(f"Invalid nominal size or length for {uid}")
        if min(lengths) <= 0 or abs(math.fsum(lengths) - row["length_m"]) > 0.0006:
            raise ValueError(f"Invalid coordination axis length for {uid}")
        # A riser belongs to its lower storey. A buried site line is relative to the ground storey.
        base = min(point[2] for point in points)
        floor = storeys[0] if site else next(
            (f for f in reversed(storeys) if f["elevation_m"] <= base + 1e-6), storeys[0])
        return {**row, "floor_id": floor["id"], "status": "PRELIMINARY", "basis": "source_xyz_centerline"}

    if conduits:
        scene["electrical_routes"] = [bind(row, False) for row in conduits]
    if works:
        nodes = works["nodes"]
        for node in nodes:
            if not all(type(node[k]) in (float, int) and math.isfinite(node[k]) for k in ("x_m", "y_m", "level_m")):
                raise ValueError("Invalid site anchor")
        scene["site_routes"] = [bind({**row, "dn_mm": row["diameter_mm"]}, True) for row in works["pipes"]]
        scene["site_nodes"] = [{**node, "floor_id": storeys[0]["id"]} for node in nodes]
        scene["site_status"] = works["status"]
