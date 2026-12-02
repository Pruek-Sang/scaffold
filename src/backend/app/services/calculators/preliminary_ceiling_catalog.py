"""Bind preliminary indoor finishes to a clear datum and source-backed overhead."""

from collections.abc import Sequence
import math
from typing import Any
import uuid

from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from app.services.calculators.floor_plate_source import read_floor_plate_region_mm

_ROOM_ENVIRONMENT = {
    **dict.fromkeys(("bedroom", "living_room", "dining_room", "hallway", "corridor", "office"), "interior_dry"),
    **dict.fromkeys(("bathroom", "kitchen", "utility"), "interior_humid"),
    "parking": "exterior_sheltered",
}
_FINISH_CODE = {
    "interior_dry": "CLG-KNAUF-CONCEALED-STD-9",
    "interior_humid": "CLG-KNAUF-CONCEALED-MOIST-9",
    "exterior_sheltered": "CLG-FIBRECEMENT-VENTED-4",
}
_DEFAULT_HEIGHT_M = 2.60
_DRAFT_SERVICE_CLEARANCE_MM = 100.


def _roof_overhead(geometry: dict[str, Any]) -> list[tuple[BaseGeometry, float, dict[str, Any]]]:
    from app.services.generators.geometry_loader import validate_frozen_roof_geometry

    ancillary = geometry.get("ancillary_geometry", {})
    vertices: dict[str, list[dict[str, Any]]] = {}
    for vertex in ancillary.get("roof_plane_boundary_vertices", []):
        vertices.setdefault(vertex["roof_plane_id"], []).append(vertex)
    overhead = []
    for roof in ancillary.get("roof_planes", []):
        frozen = roof.get("properties", {}).get("solved_geometry")
        if frozen is None:
            continue
        points: list[tuple[float, ...]] = [
            (vertex["x_m"]*1000, vertex["y_m"]*1000, vertex["z_m"]*1000)
            for vertex in sorted(vertices.get(roof["id"], []), key=lambda row: row["vertex_order"])
        ]
        model = validate_frozen_roof_geometry(frozen, points)
        region = Polygon([point[:2] for point in model["boundary_mm"]])
        if region.is_valid and region.area > 0:
            overhead.append((region, float(model["eave_elevation_mm"]), {
                "source_id": roof["id"], "geometry_sha256": model["geometry_sha256"], "kind": "roof_projection",
            }))
    return overhead


def _ceiling_stair_separation(
    outline: BaseGeometry, ceiling_z: float, passages: list[dict[str, Any]], stairs: dict[str, Any],
) -> list[dict[str, Any]] | None:
    sources = []
    for passage in passages:
        if passage.get("opening_subtype") != "stair_passage":
            return None
        access = passage["properties"]["stair_access"]
        geometry = stairs[access["stair_shaft_id"]]
        minimum = geometry["headroom"]["minimum_mm"]
        surfaces = [*geometry["landings"], *(tread for flight in geometry["flights"] for tread in flight["treads"])]
        landing = next(row for row in geometry["landings"] if row["id"] == access["landing_id"])
        if ceiling_z - landing["level_mm"] < minimum or any(
            ceiling_z - max(point[2] for point in surface["vertices_mm"]) < minimum
            and outline.intersection(Polygon([point[:2] for point in surface["vertices_mm"]])).area > 1e-6
            for surface in surfaces
        ):
            return None
        sources.append({"source_id": access["stair_shaft_id"], "opening_id": passage["id"],
                        "geometry_sha256": geometry["geometry_sha256"], "minimum_headroom_mm": minimum})
    return sources


def resolve_preliminary_ceiling_finishes(
    geometry: dict[str, Any], declared: dict[str, Any], catalog: Sequence[Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extend the explicit list without changing declared room selections."""
    supplied = declared.get("ceiling_finishes", [])
    if not isinstance(supplied, list) or any(not isinstance(row, dict) for row in supplied):
        raise ValueError("CEILING_FINISH_SOURCE: expected an explicit list of objects")
    results = list(supplied)
    parameters: list[dict[str, Any]] = []
    default_height = "ceiling_height_m" not in declared
    height = declared.get("ceiling_height_m", _DEFAULT_HEIGHT_M)
    if isinstance(height, bool) or not isinstance(height, (int, float)) or not math.isfinite(height) or height <= 0:
        return results, parameters
    by_code = {entry.code: entry for entry in catalog}
    selected_rooms = {str(row.get("room_id")) for row in supplied}
    wall_rooms: dict[str, list[dict[str, Any]]] = {}
    for wall in geometry["walls"]:
        wall_rooms.setdefault(wall["room_id"], []).append(wall)
    openings_by_room: dict[str, list[dict[str, Any]]] = {}
    for opening in geometry["openings"]:
        openings_by_room.setdefault(opening["room_id"], []).append(opening)
    floors = sorted(geometry["floors"], key=lambda floor: floor["level_z_m"])
    overhead = {
        lower["id"]: (
            (upper["level_z_m"] - upper["slab_thickness_m"]) * 1000,
            read_floor_plate_region_mm(
                upper["floor_plate_source"], floor_id=upper["id"], floor_number=upper["floor_number"],
            ), {"source_id": upper["id"], "geometry_sha256": upper["floor_plate_source"]["profile_sha256"],
                "kind": "upper_slab"},
        )
        for lower, upper in zip(floors, floors[1:]) if upper.get("floor_plate_source")
    }
    roof_regions = _roof_overhead(geometry) if default_height else []
    level_by_floor = {floor["id"]: floor["level_z_m"] * 1000 for floor in floors}
    stairs = {}
    if default_height and any(opening.get("opening_subtype") == "stair_passage" for opening in geometry["openings"]):
        from app.services.calculators.stair_access import validate_stair_access_snapshot

        validate_stair_access_snapshot(geometry)
        stairs = {shaft["id"]: shaft["properties"]["stair_geometry"]
                  for shaft in geometry["ancillary_geometry"].get("stair_shafts", [])
                  if "stair_geometry" in (shaft.get("properties") or {})}

    for room in sorted(geometry["rooms"], key=lambda row: row["id"]):
        room_id = room["id"]
        environment = _ROOM_ENVIRONMENT.get(room["room_type"])
        if room_id in selected_rooms or environment is None or room.get("status") != "preliminary":
            continue
        walls = wall_rooms.get(room_id, [])
        if not walls or min(wall["height_m"] for wall in walls) <= height:
            continue
        taller_openings = [opening for opening in openings_by_room.get(room_id, [])
                           if opening["sill_height_m"] + opening["height_m"] > height]
        if taller_openings and not default_height:
            continue
        entry = by_code.get(_FINISH_CODE[environment])
        if entry is None:
            continue
        data = entry.data or {}
        if (data.get("environment") != environment or data.get("source_status") != "PROVISIONAL"
                or not data.get("source_url") or not data.get("source_section")):
            continue
        slab = overhead.get(room["floor_id"])
        vertices = sorted(
            (row for row in geometry["boundaries"] if row["room_id"] == room_id),
            key=lambda row: row["vertex_order"],
        )
        thickness = data.get("board_thickness_mm")
        if len(vertices) < 3 or type(thickness) is not int or thickness <= 0:
            continue
        outline = Polygon([(row["x_m"] * 1000, row["y_m"] * 1000) for row in vertices])
        if not outline.is_valid or outline.is_empty:
            continue
        ceiling_level = level_by_floor[room["floor_id"]] + height*1000
        stair_sources = _ceiling_stair_separation(outline, ceiling_level, taller_openings, stairs)
        if stair_sources is None:
            continue
        clearance = _DRAFT_SERVICE_CLEARANCE_MM if default_height else 0.
        supporting_regions = []
        support_sources = []
        roof_domain = outline
        if slab is not None:
            slab_z, slab_region, slab_source = slab
            slab_contact = outline.intersection(slab_region)
            if slab_contact.area > 1e-6:
                if ceiling_level + thickness + clearance >= slab_z:
                    continue
                supporting_regions.append(slab_contact)
                support_sources.append(slab_source)
                roof_domain = outline.difference(slab_region)
        for region, minimum_z, source in roof_regions:
            if ceiling_level + thickness + clearance >= minimum_z:
                continue
            contact = roof_domain.intersection(region)
            if contact.area > 1e-6:
                supporting_regions.append(contact)
                support_sources.append(source)
        if not supporting_regions or outline.difference(unary_union(supporting_regions)).area > 1e-6:
            continue
        finish_id = str(uuid.uuid5(uuid.UUID(geometry["spec_id"]), f"ceiling:{room_id}"))
        results.append({
            "schema": "scaffold.ceiling_finish/1", "finish_id": finish_id, "room_id": room_id,
            "floor_id": room["floor_id"], "height_above_floor_mm": height * 1000,
            "material_ref": entry.code, "source_status": "derived_preliminary", "pattern": {"kind": "plain"},
            "source_ref": {
                "source_id": geometry["spec_id"], "source_path": f"architecture.ceiling_finishes[{len(results)}]",
            },
        })
        parameters.append({
            "room_id": room_id, "finish_id": finish_id, "height_above_floor_mm": height * 1000, "height_unit": "mm",
            "height_source": "Level 2 preliminary 2.60 m datum" if default_height else "architecture.ceiling_height_m",
            "service_clearance_mm": clearance, "catalog_entry_id": str(entry.id),
            "catalog_code": entry.code, "catalog_source": data, "status": "PRELIMINARY",
            "overhead_basis": "Full overhead coverage from frozen slab or roof geometry; suspension and MEP clearance remain for review",
            "overhead_sources": support_sources,
            **({"stair_passage_clearance_sources": stair_sources} if stair_sources else {}),
            "review_status": "ENGINEER REVIEW REQUIRED",
        })
    return results, parameters
