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
    run_id = scene["lineage"]["design_run_id"]
    seen: set[str] = set()
    anchors: dict[str, dict[str, Any]] = {}

    def claim(row: dict[str, Any]) -> str:
        key = row.get("id")
        if not isinstance(key, str) or not key.strip() or key in seen:
            raise ValueError(f"Invalid or duplicate coordination route or anchor {key}")
        if row.get("design_run_id", run_id) != run_id:
            raise ValueError(f"Stale coordination reference {key}")
        seen.add(key)
        return key

    if works:
        for node in works["nodes"]:
            key = claim(node)
            values = [node.get(k) for k in ("x_m", "y_m", "level_m")]
            if node.get("level_out_m") is not None:
                values.append(node["level_out_m"])
            if (node.get("system") not in ("supply", "drain", "vent", "storm")
                    or not all(type(v) in (float, int) and math.isfinite(v) for v in values)):
                raise ValueError(f"Invalid site anchor {key}")
            anchors[key] = {**node, "floor_id": storeys[0]["id"], "design_run_id": run_id}

    def bind(row: dict[str, Any], site: bool) -> dict[str, Any]:
        uid = claim(row)
        points = row.get("points")
        if (not all(isinstance(row.get(k), str) and row[k].strip() for k in ("from", "to"))
                or not isinstance(points, (list, tuple)) or len(points) < 2
                or any(not isinstance(point, (list, tuple)) or len(point) != 3
                       or not all(type(v) in (float, int) and math.isfinite(v) for v in point) for point in points)):
            raise ValueError(f"Invalid coordination route {uid}")
        if site:
            # The vent of a treatment tank starts at a tank that belongs to the drains.
            if any(anchors[row[k]]["system"] != row.get("system") and not (
                    row.get("system") == "vent" and k == "from" and anchors[row[k]]["kind"] == "treatment_tank")
                   for k in ("from", "to")):
                raise ValueError(f"Site route {uid} crosses incompatible systems")
        else:
            circuit = row.get("circuit_id")
            if (not isinstance(circuit, str) or not circuit.strip() or not uid.startswith(circuit + ":")
                    or row.get("layer") not in ("power", "lighting") or type(row.get("conductors")) is not int
                    or row["conductors"] <= 0 or ("shared" in row and type(row["shared"]) is not bool)):
                raise ValueError(f"Invalid conduit identity or conductor data for {uid}")
        lengths = [math.dist(a, b) for a, b in pairwise(points)]
        for size in (row["dn_mm"], row["length_m"]):
            if type(size) not in (float, int) or not math.isfinite(size) or size <= 0:
                raise ValueError(f"Invalid nominal size or length for {uid}")
        if not all(0 < length < math.inf for length in lengths) or abs(math.fsum(lengths) - row["length_m"]) > 0.0006:
            raise ValueError(f"Invalid coordination axis length for {uid}")
        # A riser belongs to its lower storey. A buried site line is relative to the ground storey.
        base = min(point[2] for point in points)
        floor = storeys[0] if site else next(
            (f for f in reversed(storeys) if f["elevation_m"] <= base + 1e-6), storeys[0])
        return {**row, "points": [list(point) for point in points], "design_run_id": run_id,
                "floor_id": floor["id"], "status": "PRELIMINARY", "basis": "source_xyz_centerline"}

    # Validate all layers before publishing any part of the new register.
    bound: dict[str, Any] = {}
    if conduits:
        bound["electrical_routes"] = [bind(row, False) for row in conduits]
    if works:
        bound["site_routes"] = [bind({**row, "dn_mm": row["diameter_mm"]}, True) for row in works["pipes"]]
        bound["site_nodes"] = list(anchors.values())
        bound["site_status"] = works["status"]
    scene.update(bound)
