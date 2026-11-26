"""Exact preliminary storey coverage, separate from the solved roof surfaces."""
from __future__ import annotations

from hashlib import sha256
import json
from typing import Any

from shapely import get_parts, normalize, set_precision, union_all
from shapely.affinity import scale
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry

from app.services.calculators.floor_plate_source import validate_floor_plate_sources


KEY = "coverage_basis"
SCHEMA = "scaffold.roof_storey_coverage/1"
SCOPE = "architectural_coverage_not_roof_surface_or_bearing"
OUTLINE = "ROOF_COVERAGE_OUTLINE"
NOTE = "ROOF_COVERAGE_NOTE"
_GRID_MM = .001


def _digest(value: dict[str, Any]) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _parts(region: BaseGeometry) -> list[dict[str, Any]]:
    def ring(values: Any) -> list[list[float]]:
        return [[round(x, 3), round(y, 3)] for x, y in list(values.coords)[:-1]]

    parts = sorted((p for p in get_parts(normalize(region)) if isinstance(p, Polygon) and not p.is_empty),
                   key=lambda p: tuple(p.exterior.coords))
    return [{"exterior_mm": ring(p.exterior), "holes_mm": sorted(ring(hole) for hole in p.interiors)}
            for p in parts]


def _derive(snapshot: dict[str, Any], roof: dict[str, Any]) -> dict[str, Any]:
    gross_regions: dict[str, Polygon | MultiPolygon] = {}
    profiles = validate_floor_plate_sources(snapshot, gross_regions=gross_regions)
    if not profiles or len(profiles) < 2:
        raise ValueError("ROOF_COVERAGE_SOURCE: complete frozen multi-storey floor source required")
    floors = sorted(snapshot["floors"], key=lambda row: row["level_z_m"], reverse=True)
    if roof["floor_id"] != floors[0]["id"] or any(a["level_z_m"] <= b["level_z_m"]
                                                for a, b in zip(floors, floors[1:])):
        raise ValueError("ROOF_COVERAGE_SOURCE: roof floor or storey order is ambiguous")
    by_floor = {str(row["floor_id"]): row for row in profiles}
    higher: BaseGeometry = Polygon()
    zones = []
    for floor in floors:
        identity = floor["id"]
        gross = set_precision(scale(gross_regions[identity], xfact=1000, yfact=1000, origin=(0, 0)), _GRID_MM)
        exposed = gross.difference(higher, grid_size=_GRID_MM)
        zones.append({
            "floor_id": identity, "floor_number": floor["floor_number"],
            "floor_profile_sha256": by_floor[identity]["profile_sha256"],
            "area_m2": exposed.area/1e6, "regions": _parts(exposed),
        })
        higher = union_all([higher, gross], grid_size=_GRID_MM)
    body = {"schema": SCHEMA, "units": "mm", "scope": SCOPE,
            "roof_plane_id": roof["id"], "roof_geometry_sha256": roof["properties"]["solved_geometry"]["geometry_sha256"],
            "source_status": "derived_preliminary", "zones": zones}
    return {**body, "coverage_sha256": _digest(body)}


def freeze_roof_storey_coverage(snapshot: dict[str, Any]) -> None:
    roofs = snapshot["ancillary_geometry"]["roof_planes"]
    if len(roofs) != 1 or len(snapshot["floors"]) < 2:
        return
    roof = roofs[0]
    props = roof.get("properties") or {}
    provenance = props.get("input_provenance") or {}
    if (roof.get("source") == "ai" and roof.get("status") == "preliminary"
            and roof.get("floor_id") == max(snapshot["floors"], key=lambda row: row["floor_number"])["id"]
            and provenance.get("footprint_mm", {}).get("basis") == "wall_envelope"
            and "solved_geometry" in props):
        props[KEY] = _derive(snapshot, roof)


def validate_roof_storey_coverage(snapshot: dict[str, Any]) -> None:
    for roof in snapshot["ancillary_geometry"]["roof_planes"]:
        props = roof.get("properties") or {}
        if KEY in props and props[KEY] != _derive(snapshot, roof):
            raise ValueError("ROOF_COVERAGE_SOURCE: frozen coverage differs from storey geometry")


def read_roof_storey_coverage(roof: dict[str, Any]) -> dict[str, Any] | None:
    props = roof.get("properties") or {}
    if KEY not in props:
        return None
    coverage = props[KEY]
    if (not isinstance(coverage, dict) or coverage.get("schema") != SCHEMA
            or coverage.get("units") != "mm" or coverage.get("scope") != SCOPE
            or coverage.get("roof_plane_id") != str(roof["id"])
            or coverage.get("roof_geometry_sha256") != props["solved_geometry"]["geometry_sha256"]
            or coverage.get("coverage_sha256") != _digest({k: v for k, v in coverage.items() if k != "coverage_sha256"})):
        raise ValueError("ROOF_COVERAGE_SOURCE: invalid drawing basis or geometry binding")
    return coverage
