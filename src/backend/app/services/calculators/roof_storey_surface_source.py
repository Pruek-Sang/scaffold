"""Explicit new-run roof surfaces from frozen storey geometry, not structural design."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
from typing import Any
from uuid import UUID, uuid5

from shapely.geometry import Polygon

from app.services.calculators.roof_coverage_source import _derive
from app.services.calculators.roof_geometry import (
    build_roof_edge_trim, solve_declared_gable_roof, solve_declared_mono_roof,
)

KEY = "roof_storey_surface_basis"
INPUT_SCHEMA = "scaffold.roof_storey_surfaces_input/1"
SCHEMA = "scaffold.roof_storey_surfaces/1"


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _number(value: Any, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"ROOF_STOREY_SOURCE:{path}: finite explicit number required")
    return float(value)


def propose_storey_roof_surfaces(snapshot: dict[str, Any], declaration: Any) -> dict[str, Any]:
    """Derive only an explicitly requested private new-run surface inventory."""
    if KEY in snapshot:
        raise ValueError("ROOF_STOREY_SOURCE: cannot rederive an already frozen inventory")
    if not isinstance(declaration, dict) or declaration.get("schema") != INPUT_SCHEMA:
        raise ValueError("ROOF_STOREY_SOURCE: unsupported declaration schema")
    rows = declaration.get("levels")
    if not isinstance(rows, list) or not rows:
        raise ValueError("ROOF_STOREY_SOURCE: nonempty level declarations required")
    roof_rows = snapshot["ancillary_geometry"]["roof_planes"]
    if len(roof_rows) != 1:
        raise ValueError("ROOF_STOREY_SOURCE: one editable parent roof required")
    parent = roof_rows[0]
    props = parent["properties"]
    if (parent.get("source") != "ai" or parent.get("status") != "preliminary"
            or parent.get("design_run_id") is not None
            or any(key in props for key in ("structure_layout", "structure_bearings", "drainage_layout",
                                           "drainage_hydraulics", "member_calculations", "member_calculation_report",
                                           "frame_analysis", "frame_analysis_report"))):
        raise ValueError("ROOF_STOREY_SOURCE: cannot replace protected or geometry-bound source")
    coverage = _derive(snapshot, parent)
    by_floor = {floor["id"]: floor for floor in snapshot["floors"]}
    declarations = {}
    for row in rows:
        if not isinstance(row, dict) or type(row.get("floor_number")) is not int:
            raise ValueError("ROOF_STOREY_SOURCE: explicit integer floor number required")
        number = row["floor_number"]
        if number in declarations:
            raise ValueError("ROOF_STOREY_SOURCE: duplicate floor declaration")
        declarations[number] = row
    if set(declarations) != {zone["floor_number"] for zone in coverage["zones"]}:
        raise ValueError("ROOF_STOREY_SOURCE: declarations must cover every storey exactly once")
    site = snapshot["ancillary_geometry"]["site_boundary_vertices"]
    parcel = Polygon([(p["x_m"]*1000, p["y_m"]*1000) for p in sorted(site, key=lambda p: p["vertex_order"])])
    if not parcel.is_valid or parcel.area <= 0:
        raise ValueError("ROOF_STOREY_SOURCE: actual parcel boundary required")
    planes, vertices, inventory = [], [], []
    for zone in coverage["zones"]:
        floor = by_floor[zone["floor_id"]]
        row = declarations[zone["floor_number"]]
        family = row.get("type")
        if not isinstance(family, str):
            raise ValueError("ROOF_STOREY_SOURCE: explicit roof family required")
        solver = {"gable_roof": solve_declared_gable_roof, "mono_pitch": solve_declared_mono_roof}.get(family)
        if solver is None:
            raise ValueError("ROOF_STOREY_SOURCE: unsupported explicit roof family")
        pitch = _number(row.get("slope_deg"), "slope_deg")
        direction = _number(row.get("slope_direction_deg"), "slope_direction_deg")
        overhang = _number(row.get("overhang_mm"), "overhang_mm")
        eave = _number(row.get("eave_elevation_mm"), "eave_elevation_mm")
        if eave <= floor["level_z_m"]*1000:
            raise ValueError("ROOF_STOREY_SOURCE: roof eave must be above its owning floor")
        if zone is coverage["zones"][0]:
            walls = [w for w in snapshot["walls"] if w["floor_id"] == floor["id"] and w["is_exterior"]]
            if not walls or any(abs((floor["level_z_m"]+w["height_m"])*1000-eave) > .001 for w in walls):
                raise ValueError("ROOF_STOREY_SOURCE: upper eave differs from actual exterior wall heads")
        part_shapes: list[Polygon] = []
        for index, region in enumerate(zone["regions"]):
            if region["holes_mm"]:
                raise ValueError("ROOF_STOREY_SOURCE: roof region with internal void needs explicit design")
            solved = solver(footprint_mm=region["exterior_mm"], roof_type=family, slope_deg=pitch,
                            slope_direction_deg=direction, overhang_mm=overhang, eave_elevation_mm=eave)
            shape = Polygon([p[:2] for p in solved["boundary_mm"]])
            if shape.difference(parcel).area > .001:
                raise ValueError("ROOF_STOREY_SOURCE: declared roof overhang extends outside parcel")
            if any(shape.intersection(previous).area > .001 for previous in part_shapes):
                raise ValueError("ROOF_STOREY_SOURCE: expanded parts overlap within a storey")
            part_shapes.append(shape)
            identity = str(uuid5(UUID(parent["id"]), f"storey:{floor['id']}:part:{index}"))
            trim = build_roof_edge_trim(solved, fascia_drop_mm=props["edge_trim"]["fascia_drop_mm"],
                                       source_status=props["edge_trim"]["source_status"])
            plane = {**deepcopy(parent), "id": identity, "floor_id": floor["id"],
                     "plane_label": f"R-L{floor['floor_number']}-{index+1}", "roof_type_code": family,
                     "slope_deg": pitch, "slope_direction_deg": direction, "overhang_m": overhang/1000,
                     "eave_elevation_m": eave/1000, "ridge_elevation_m": solved["ridge_elevation_mm"]/1000,
                     "properties": {"solved_geometry": solved, "edge_trim": trim,
                         "source_rule": SCHEMA, "source_parent_roof_id": parent["id"],
                         "floor_profile_sha256": zone["floor_profile_sha256"],
                         "gaps": sorted(set(solved["gaps"]+trim["gaps"]+[
                             "ROOF_STOREY_JUNCTION_NEEDS_ENGINEER_INPUT"]))}}
            planes.append(plane)
            for order, point in enumerate(solved["boundary_mm"], 1):
                vertices.append({"id": str(uuid5(UUID(identity), f"vertex:{order}")),
                    "roof_plane_id": identity, "project_id": snapshot["project_id"], "vertex_order": order,
                    "x_m": point[0]/1000, "y_m": point[1]/1000, "z_m": point[2]/1000,
                    "status": "preliminary", "source": "ai", "confidence": None})
            inventory.append({"roof_plane_id": identity, "floor_id": floor["id"], "part_index": index,
                              "geometry_sha256": solved["geometry_sha256"], "plan_area_m2": solved["plan_area_m2"],
                              "surface_area_m2": solved["surface_area_m2"]})
    for upper in planes:
        for lower in planes:
            if by_floor[upper["floor_id"]]["level_z_m"] <= by_floor[lower["floor_id"]]["level_z_m"]:
                continue
            if lower["ridge_elevation_m"] >= upper["eave_elevation_m"]:
                raise ValueError("ROOF_STOREY_SOURCE: lower high level reaches upper eave; explicit junction required")
    proposal = deepcopy(snapshot)
    body = {"schema": SCHEMA, "units": "mm", "source_status": "derived_preliminary",
            "declaration": deepcopy(declaration), "parent_roof": deepcopy(parent),
            "parent_vertices": deepcopy(snapshot["ancillary_geometry"]["roof_plane_boundary_vertices"]),
            "coverage_sha256": coverage["coverage_sha256"], "surfaces": inventory,
            "plan_area_m2": math.fsum(item["plan_area_m2"] for item in inventory),
            "surface_area_m2": math.fsum(item["surface_area_m2"] for item in inventory),
            "statement": "Explicit new-run roof surfaces; support, flashing and drainage require engineer design."}
    proposal[KEY] = {**body, "basis_sha256": _digest(body)}
    proposal["ancillary_geometry"]["roof_planes"] = planes
    proposal["ancillary_geometry"]["roof_plane_boundary_vertices"] = vertices
    return proposal


def read_storey_roof_surface_basis(snapshot: dict[str, Any]) -> dict[str, Any] | None:
    """Recompute from the owning frozen floors instead of trusting a rehashed drawing."""
    if KEY not in snapshot:
        return None
    from app.services.calculators.roof_drainage_draft import without_verified_eave_drainage

    snapshot = without_verified_eave_drainage(snapshot)
    from app.services.calculators.roof_framing_draft import KEY as FRAMING_KEY, read_roof_framing_basis

    framing = read_roof_framing_basis(snapshot)
    if framing is not None:
        # Strip ONLY a fully recomputed subsequent derivation, not arbitrary
        # extra properties, before verifying its owning roof surface source.
        snapshot = deepcopy(snapshot)
        snapshot["ancillary_geometry"]["roof_planes"] = deepcopy(framing["parents"])
        del snapshot[FRAMING_KEY]
    basis = snapshot[KEY]
    if not isinstance(basis, dict) or basis.get("schema") != SCHEMA:
        raise ValueError("ROOF_STOREY_SOURCE: invalid basis schema")
    source = deepcopy(snapshot)
    del source[KEY]
    source["ancillary_geometry"]["roof_planes"] = [deepcopy(basis["parent_roof"])]
    source["ancillary_geometry"]["roof_plane_boundary_vertices"] = deepcopy(basis["parent_vertices"])
    expected = propose_storey_roof_surfaces(source, basis["declaration"])
    if any(expected[key] != snapshot[key] for key in (KEY, "ancillary_geometry")):
        raise ValueError("ROOF_STOREY_SOURCE: frozen surfaces differ from their source")
    return deepcopy(basis)
