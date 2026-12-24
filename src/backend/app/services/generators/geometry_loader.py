"""Load geometry data from spec_json or fixture JSON into typed dataclasses.

All geometry is stored in METERS. Conversion to MM happens at render time
(multiply by 1000) so that downstream generators work with a single unit.

Typical usage:
    geo = load_geometry(input_data.spec_json)
    for fp in geo.footings: ...

Or for tests:
    geo = load_geometry_from_fixture("path/to/fixture.json")
"""

from __future__ import annotations

from copy import deepcopy

import hashlib
import json
import logging
import math
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.generators.drawing_conventions import safe_float
from app.services.generators.site_footprint import SiteFootprintModel, build_site_footprint, legacy_vertices
from app.services.house_source_ledger import aggregate_geometry_source_status

if TYPE_CHECKING:
    from app.services.generators.roof_drainage_model import RoofDrainageHydraulics

logger = logging.getLogger("scaffold.generators.geometry_loader")


def validate_frozen_roof_geometry(
    solved: Any, boundary_mm: list[list[float]] | list[tuple[float, ...]],
) -> dict[str, Any]:
    """Check frozen-model binding/units before either renderer emits entities.

    This is not an independent engineering or geometric truth oracle.
    """
    if not isinstance(solved, dict) or type(solved.get("schema_version")) is not int or solved["schema_version"] != 1:
        raise ValueError("Unsupported frozen roof model schema")
    payload = {key: value for key, value in solved.items() if key != "geometry_sha256"}
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    ).hexdigest()
    if solved.get("geometry_sha256") != digest:
        raise ValueError("Frozen roof geometry checksum mismatch")
    if solved.get("units") != {"coordinates": "mm", "area": "m2", "angle": "deg"}:
        raise ValueError("Unsupported frozen roof model units")
    from app.services.calculators.roof_geometry import DECLARED_ROOF_SOLVERS

    solver = DECLARED_ROOF_SOLVERS.get(solved.get("solver_id",""))
    if solver is not None and solved != solver(roof_type=solved["roof_family"], **solved["inputs"]):
        raise ValueError("Frozen declared roof differs from its planar source")
    source_boundary = solved["boundary_mm"]
    if (
        len(boundary_mm) != len(source_boundary)
        or any(len(point) not in (2, 3) or any(
            isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) for value in point
        ) for point in boundary_mm)
        or any(math.dist(raw, frozen[:len(raw)]) > 1.0
               for raw, frozen in zip(boundary_mm, source_boundary))
    ):
        raise ValueError("Frozen roof boundary differs from exported source")
    return solved

# ── Typed geometry containers ────────────────────────────────────────────────


@dataclass
class FloorLevel:
    """A single floor level with elevation and slab thickness."""

    floor_number: int
    name: str
    z_top_mm: float = 0.0
    z_bottom_mm: float = -150.0
    slab_thickness_mm: float = 150.0


@dataclass
class WallSegment:
    """A wall segment between two points."""

    start_x_m: float
    start_y_m: float
    end_x_m: float
    end_y_m: float
    thickness_m: float = 0.15
    height_m: float = 2.8
    is_exterior: bool = False


@dataclass
class Opening:
    """An opening (door/window) within a wall."""

    width_m: float = 0.9
    height_m: float = 2.1
    sill_height_m: float = 0.0
    position_along_wall_m: float = 0.0
    opening_type: str = "door"


@dataclass
class StructuralGrid:
    """A single structural grid axis line."""

    axis_label: str
    axis_direction: str  # "X" or "Y"
    position_m: float = 0.0


@dataclass
class GridColumn:
    """A structural column at a grid intersection."""

    column_label: str
    x_m: float
    y_m: float
    section_width_m: float = 0.2
    section_depth_m: float = 0.2


@dataclass
class Footing:
    """A foundation footing."""

    footing_type_code: str
    x_m: float
    y_m: float
    width_m: float = 1.2
    length_m: float = 1.2
    depth_m: float = 0.3
    bearing_capacity_kpa: float = 150.0
    soil_type: str = "stiff_clay"
    foundation_depth_m: float = 1.5


@dataclass
class GradeBeam:
    """A grade beam connecting two footings."""

    start_x_m: float
    start_y_m: float
    end_x_m: float
    end_y_m: float
    width_m: float = 0.25
    height_m: float = 0.3


@dataclass
class RoofPlane:
    """A single roof plane with slope, boundary, and drainage."""

    plane_label: str
    slope_deg: float = 25.0
    slope_direction_deg: float = 0.0
    ridge_elevation_m: float = 0.0
    eave_elevation_m: float = 0.0
    overhang_m: float = 0.6
    material: str = "metal_sheet"
    boundary_vertices: list[tuple[float, float, float]] = field(default_factory=list)
    downspout_positions: list[tuple[float, float]] = field(default_factory=list)
    drainage_type: str = "gutter_downspout"
    roof_type_code: str = "roof"
    solved_geometry: dict[str, Any] | None = None
    edge_trim: dict[str, Any] | None = None
    gaps: tuple[str, ...] = ()
    roof_plane_id: str | None = None
    drainage_layout: dict[str, Any] | None = None
    drainage_hydraulics: RoofDrainageHydraulics | None = None


def roof_drainage_layout_source(roof: RoofPlane) -> dict[str, Any]:
    """Adapt stored metres to the shared mm plan contract;never derive a layout."""
    properties: dict[str, Any] = {"solved_geometry": roof.solved_geometry}
    if roof.drainage_layout is not None:
        properties["drainage_layout"] = roof.drainage_layout
    return {"id": roof.roof_plane_id,
        "vertices": [tuple(value*1000 for value in point) for point in roof.boundary_vertices],
        "properties": properties,
        "downspout_positions": [{"x_mm":x*1000,"y_mm":y*1000} for x,y in roof.downspout_positions]}


def _validate_roof_drainage_sources(planes: list[RoofPlane]) -> None:
    from app.services.generators.roof_drainage_model import validate_roof_drainage_layout

    for roof in planes:
        if roof.drainage_layout is not None:
            validate_roof_drainage_layout(roof_drainage_layout_source(roof))


def _validate_raw_roof_drainage(source_id: object, properties: dict[str, Any],
                                vertices: list[tuple[float, float, float]]) -> RoofDrainageHydraulics | None:
    """Check original legacy values before permissive legacy numeric conversion."""
    from app.services.generators.roof_drainage_model import (
        validate_roof_drainage_hydraulics,
        validate_roof_drainage_layout,
    )

    if "drainage_layout" not in properties and "drainage_hydraulics" not in properties:
        return None
    plane = {"id": source_id, "properties": properties,
             "vertices": [tuple(value*1000 for value in point) for point in vertices]}
    layout = validate_roof_drainage_layout(plane)
    return validate_roof_drainage_hydraulics(plane, layout)


@dataclass
class SectionLine:
    """A section cut line through the building."""

    section_id: str
    start_x_m: float
    start_y_m: float
    end_x_m: float
    end_y_m: float
    view_direction: str = "looking_east"


@dataclass
class SiteVertex:
    """Site vertex; is_road_frontage marks its outgoing polygon edge."""

    x_m: float
    y_m: float
    is_road_frontage: bool = False


@dataclass
class UtilityMeter:
    """A utility connection point on site."""

    x_m: float
    y_m: float
    meter_type: str = "cold_supply"


@dataclass
class RoadFrontage:
    """A road frontage segment on the site boundary."""

    start_vertex_index: int = 0
    end_vertex_index: int = 1
    road_name: str = "Public Road"
    road_width_m: float | None = None
    source_status: str | None = None


@dataclass
class SetbackRules:
    """Setback distances from the site boundary."""

    front_m: float = 4.0
    rear_m: float = 4.0
    left_m: float = 4.0
    right_m: float = 4.0


@dataclass
class RoomBoundary:
    """A room boundary polygon vertex."""

    x_m: float
    y_m: float
    vertex_order: int = 0
    room_id: str = ""


@dataclass
class GeometryData:
    """Container for all geometry data extracted from a spec/fixture.

    ``source_status`` tracks how geometry was loaded:
        - "preliminary": loaded from spec_json (default)
        - "verified": loaded from DB with complete coordinates
        - "needs_data": loaded from DB but some rows have missing coords

    ``db_row_statuses`` maps table_name → worst status across loaded rows.
    """

    floors: list[FloorLevel] = field(default_factory=list)
    walls: list[WallSegment] = field(default_factory=list)
    openings: list[Opening] = field(default_factory=list)
    roof_planes: list[RoofPlane] = field(default_factory=list)
    structural_grids: list[StructuralGrid] = field(default_factory=list)
    columns: list[GridColumn] = field(default_factory=list)
    footings: list[Footing] = field(default_factory=list)
    grade_beams: list[GradeBeam] = field(default_factory=list)
    section_lines: list[SectionLine] = field(default_factory=list)
    site_boundary: list[SiteVertex] = field(default_factory=list)
    utility_meters: list[UtilityMeter] = field(default_factory=list)
    road_frontages: list[RoadFrontage] = field(default_factory=list)
    setback_rules: SetbackRules = field(default_factory=SetbackRules)
    room_boundary_vertices: list[RoomBoundary] = field(default_factory=list)
    building_footprint_vertices: list[tuple[float, float]] = field(default_factory=list)
    source_status: str = "preliminary"  # "verified" | "preliminary" | "needs_data"
    db_row_statuses: dict[str, str] = field(default_factory=dict)
    is_db_backed: bool = False
    site_footprint: SiteFootprintModel | None = None


# ── Loader functions ─────────────────────────────────────────────────────────


def _safe_get(obj: dict[str, Any] | None, key: str, default: Any = None) -> Any:
    """Safely get a key from an optional dict."""
    if obj is None:
        return default
    return obj.get(key, default)


def _parse_floors(data: dict[str, Any]) -> list[FloorLevel]:
    """Parse floor levels from spec_json."""
    raw = data.get("floors", [])
    if not isinstance(raw, list):
        return []
    result: list[FloorLevel] = []
    for item in raw:
        if not isinstance(item, dict):
            logger.warning("_parse_floors: skipping non-dict item: %s", type(item).__name__)
            continue
        props = item.get("properties", {})
        if "drainage_layout" in props and not isinstance(props["drainage_layout"], dict):
            raise ValueError("ROOF_DRAINAGE_SOURCE: properties.drainage_layout: expected mapping")
        floor = FloorLevel(
            floor_number=int(safe_float(item.get("floor_number", 1), 1)),
            name=str(item.get("name", f"Floor {item.get('floor_number', 1)}")),
            z_top_mm=safe_float(props.get("z_top_mm", 0.0), 0.0),
            z_bottom_mm=safe_float(props.get("z_bottom_mm", -150.0), -150.0),
            slab_thickness_mm=safe_float(props.get("slab_thickness_mm", 150.0), 150.0),
        )
        result.append(floor)
    return result


def _parse_walls(data: dict[str, Any]) -> list[WallSegment]:
    raw = data.get("wall_segments", [])
    if not isinstance(raw, list):
        return []
    result: list[WallSegment] = []
    for item in raw:
        if not isinstance(item, dict):
            logger.warning("_parse_walls: skipping non-dict item: %s", type(item).__name__)
            continue
        wall = WallSegment(
            start_x_m=safe_float(item.get("start_x_m", 0.0), 0.0),
            start_y_m=safe_float(item.get("start_y_m", 0.0), 0.0),
            end_x_m=safe_float(item.get("end_x_m", 4.0), 4.0),
            end_y_m=safe_float(item.get("end_y_m", 6.0), 6.0),
            thickness_m=safe_float(item.get("thickness_m", 0.15), 0.15),
            height_m=safe_float(item.get("height_m", 2.8), 2.8),
            is_exterior=bool(item.get("is_exterior", False)),
        )
        result.append(wall)
    return result


def _parse_openings(data: dict[str, Any]) -> list[Opening]:
    raw = data.get("openings", [])
    if not isinstance(raw, list):
        return []
    result: list[Opening] = []
    for item in raw:
        if not isinstance(item, dict):
            logger.warning("_parse_openings: skipping non-dict item: %s", type(item).__name__)
            continue
        result.append(Opening(
            width_m=safe_float(item.get("width_m", 0.9), 0.9),
            height_m=safe_float(item.get("height_m", 2.1), 2.1),
            sill_height_m=safe_float(item.get("sill_height_m", 0.0), 0.0),
            position_along_wall_m=safe_float(item.get("position_along_wall_m", 0.0), 0.0),
            opening_type=str(item.get("opening_type", "door")),
        ))
    return result


def _parse_roof_planes(data: dict[str, Any]) -> list[RoofPlane]:
    raw = data.get("roof_planes", [])
    if not isinstance(raw, list):
        return []
    result: list[RoofPlane] = []
    for item in raw:
        if not isinstance(item, dict):
            logger.warning("_parse_roof_planes: skipping non-dict item: %s", type(item).__name__)
            continue
        props = item.get("properties", {})
        downspouts_raw = props.get("downspout_positions", [])
        downspout_positions: list[tuple[float, float]] = []
        if isinstance(downspouts_raw, list):
            for ds in downspouts_raw:
                downspout_positions.append((
                    safe_float(ds.get("x_m", 0.0), 0.0),
                    safe_float(ds.get("y_m", 0.0), 0.0),
                ))
        plane = RoofPlane(
            plane_label=str(item.get("plane_label", "R1")),
            slope_deg=safe_float(item.get("slope_deg", 25.0), 25.0),
            slope_direction_deg=safe_float(item.get("slope_direction_deg", 0.0), 0.0),
            ridge_elevation_m=safe_float(item.get("ridge_elevation_m", 0.0), 0.0),
            eave_elevation_m=safe_float(item.get("eave_elevation_m", 0.0), 0.0),
            overhang_m=safe_float(item.get("overhang_m", 0.6), 0.6),
            material=str(item.get("material", "metal_sheet")),
            downspout_positions=downspout_positions,
            drainage_type=str(props.get("drainage_type", "gutter_downspout")),
            roof_type_code=str(item.get("roof_type_code") or "roof"),
            solved_geometry=deepcopy(props.get("solved_geometry")),
            edge_trim=deepcopy(props.get("edge_trim")),
            gaps=tuple(props.get("gaps") or ()),
            roof_plane_id=str(item["id"]) if item.get("id") is not None else None,
            drainage_layout=deepcopy(props.get("drainage_layout")),
        )
        result.append(plane)
    return result


def _parse_roof_boundary_vertices(data: dict[str, Any], roof_plane_id: str) -> list[tuple[float, float, float]]:
    """Extract boundary vertices for a specific roof plane."""
    raw = data.get("roof_plane_boundary_vertices", [])
    if not isinstance(raw, list):
        return []
    vertices = [
        v for v in raw
        if isinstance(v, dict) and str(v.get("roof_plane_id", "")) == roof_plane_id
    ]
    vertices.sort(key=lambda v: int(v.get("vertex_order", 0)))
    return [
        (
            safe_float(v.get("x_m", 0.0), 0.0),
            safe_float(v.get("y_m", 0.0), 0.0),
            safe_float(v.get("z_m", 0.0), 0.0),
        )
        for v in vertices
    ]


def _assign_roof_boundaries(data: dict[str, Any], planes: list[RoofPlane]) -> None:
    """Assign boundary vertices from dataset to each roof plane."""
    raw_vertices = data.get("roof_plane_boundary_vertices", [])
    if not isinstance(raw_vertices, list):
        raw_vertices = []
    raw_planes = data.get("roof_planes", [])
    if not isinstance(raw_planes, list):
        raw_planes = []

    for i, raw_plane in enumerate(raw_planes):
        if i >= len(planes):
            break
        plane_id = str(raw_plane.get("id", ""))
        plane_vertices = [
            v for v in raw_vertices
            if isinstance(v, dict) and str(v.get("roof_plane_id", "")) == plane_id
        ]
        plane_vertices.sort(key=lambda v: int(v.get("vertex_order", 0)))
        vertices_list: list[tuple[float, float, float]] = [
            (safe_float(v.get("x_m", 0.0), 0.0),
             safe_float(v.get("y_m", 0.0), 0.0),
             safe_float(v.get("z_m", 0.0), 0.0))
            for v in plane_vertices
            if isinstance(v, dict)
        ]
        planes[i].boundary_vertices = vertices_list
        planes[i].drainage_hydraulics = _validate_raw_roof_drainage(
            plane_id, raw_plane.get("properties") or {}, vertices_list,
        )


def _parse_structural_grids(data: dict[str, Any]) -> list[StructuralGrid]:
    raw = data.get("structural_grids", [])
    if not isinstance(raw, list):
        return []
    result: list[StructuralGrid] = []
    for item in raw:
        if not isinstance(item, dict):
            logger.warning("_parse_structural_grids: skipping non-dict item: %s", type(item).__name__)
            continue
        result.append(StructuralGrid(
            axis_label=str(item.get("axis_label", "1")),
            axis_direction=str(item.get("axis_direction", "X")),
            position_m=safe_float(item.get("position_m", 0.0), 0.0),
        ))
    return result


def _parse_columns(data: dict[str, Any]) -> list[GridColumn]:
    raw = data.get("columns", [])
    if not isinstance(raw, list):
        return []
    result: list[GridColumn] = []
    for item in raw:
        if not isinstance(item, dict):
            logger.warning("_parse_columns: skipping non-dict item: %s", type(item).__name__)
            continue
        result.append(GridColumn(
            column_label=str(item.get("column_label", "C1")),
            x_m=safe_float(item.get("x_m", 0.0), 0.0),
            y_m=safe_float(item.get("y_m", 0.0), 0.0),
            section_width_m=safe_float(item.get("section_width_m", 0.2), 0.2),
            section_depth_m=safe_float(item.get("section_depth_m", 0.2), 0.2),
        ))
    return result


def _parse_footings(data: dict[str, Any]) -> list[Footing]:
    raw = data.get("footings", [])
    if not isinstance(raw, list):
        return []
    result: list[Footing] = []
    for item in raw:
        if not isinstance(item, dict):
            logger.warning("_parse_footings: skipping non-dict item: %s", type(item).__name__)
            continue
        props = item.get("properties", {})
        result.append(Footing(
            footing_type_code=str(item.get("footing_type_code", "F1")),
            x_m=safe_float(item.get("x_m", 0.0), 0.0),
            y_m=safe_float(item.get("y_m", 0.0), 0.0),
            width_m=safe_float(item.get("width_m", 1.2), 1.2),
            length_m=safe_float(item.get("length_m", 1.2), 1.2),
            depth_m=safe_float(item.get("depth_m", 0.3), 0.3),
            bearing_capacity_kpa=safe_float(item.get("bearing_capacity_kpa", 150.0), 150.0),
            soil_type=str(props.get("soil_type", "stiff_clay")),
            foundation_depth_m=safe_float(props.get("foundation_depth_m", 1.5), 1.5),
        ))
    return result


def _parse_grade_beams(data: dict[str, Any]) -> list[GradeBeam]:
    raw = data.get("grade_beams", [])
    if not isinstance(raw, list):
        return []
    result: list[GradeBeam] = []
    for item in raw:
        if not isinstance(item, dict):
            logger.warning("_parse_grade_beams: skipping non-dict item: %s", type(item).__name__)
            continue
        result.append(GradeBeam(
            start_x_m=safe_float(item.get("start_x_m", 0.0), 0.0),
            start_y_m=safe_float(item.get("start_y_m", 0.0), 0.0),
            end_x_m=safe_float(item.get("end_x_m", 4.0), 4.0),
            end_y_m=safe_float(item.get("end_y_m", 6.0), 6.0),
            width_m=safe_float(item.get("width_m", 0.25), 0.25),
            height_m=safe_float(item.get("height_m", 0.3), 0.3),
        ))
    return result


def _parse_section_lines(data: dict[str, Any]) -> list[SectionLine]:
    raw = data.get("section_lines", [])
    if not isinstance(raw, list):
        return []
    result: list[SectionLine] = []
    for item in raw:
        if not isinstance(item, dict):
            logger.warning("_parse_section_lines: skipping non-dict item: %s", type(item).__name__)
            continue
        start = item.get("start_point", {})
        end = item.get("end_point", {})
        result.append(SectionLine(
            section_id=str(item.get("section_id", "A-A")),
            start_x_m=safe_float(start.get("x_m", 0.0), 0.0) if isinstance(start, dict) else 0.0,
            start_y_m=safe_float(start.get("y_m", 0.0), 0.0) if isinstance(start, dict) else 0.0,
            end_x_m=safe_float(end.get("x_m", 10.0), 10.0) if isinstance(end, dict) else 10.0,
            end_y_m=safe_float(end.get("y_m", 0.0), 0.0) if isinstance(end, dict) else 0.0,
            view_direction=str(item.get("view_direction", "looking_east")),
        ))
    return result


def _parse_site_boundary(data: dict[str, Any]) -> list[SiteVertex]:
    raw = data.get("site_boundary_vertices", [])
    if not isinstance(raw, list):
        return []
    result: list[SiteVertex] = []
    sorted_raw = sorted(raw, key=lambda v: int(v.get("vertex_order", 0)) if isinstance(v, dict) else 0)
    for item in sorted_raw:
        if not isinstance(item, dict):
            logger.warning("_parse_site_boundary: skipping non-dict item: %s", type(item).__name__)
            continue
        props = item.get("properties", {})
        result.append(SiteVertex(
            x_m=safe_float(item.get("x_m", 0.0), 0.0),
            y_m=safe_float(item.get("y_m", 0.0), 0.0),
            is_road_frontage=bool(props.get("is_road_frontage", False)) if isinstance(props, dict) else False,
        ))
    return result


def _parse_utility_meters(data: dict[str, Any]) -> list[UtilityMeter]:
    project = data.get("project", {})
    props = project.get("properties", {}) if isinstance(project, dict) else {}
    utilities = props.get("utility_connections", {})
    if not isinstance(utilities, dict):
        return []
    result: list[UtilityMeter] = []
    for meter_type, meter_data in utilities.items():
        if isinstance(meter_data, dict):
            result.append(UtilityMeter(
                x_m=safe_float(meter_data.get("x_m", 0.0), 0.0),
                y_m=safe_float(meter_data.get("y_m", 0.0), 0.0),
                meter_type=str(meter_data.get("type", meter_type)),
            ))
    return result


def _parse_road_frontages(data: dict[str, Any]) -> list[RoadFrontage]:
    project = data.get("project", {})
    props = project.get("properties", {}) if isinstance(project, dict) else {}
    raw = props.get("road_frontage", [])
    if not isinstance(raw, list):
        return []
    if not raw:
        raw = []
        vertices = data.get("site_boundary_vertices", [])
        if not isinstance(vertices, list):
            return []
        ordered = sorted((row for row in vertices if isinstance(row, dict)),
                         key=lambda row: int(row.get("vertex_order", 0)))
        if len(ordered) < 2:
            return []
        for vertex in ordered:
            properties = vertex.get("properties")
            declared = properties.get("road_frontage") if isinstance(properties, dict) else None
            if isinstance(declared, list):
                raw.extend(row for row in declared if isinstance(row, dict)
                           and all(type(row.get(key)) is int and 0 <= row[key] < len(ordered)
                                   for key in ("start_vertex_index", "end_vertex_index")))
        declared_edges = {(row.get("start_vertex_index"), row.get("end_vertex_index")) for row in raw}
        # Flags describe outgoing edges. Keep unknown widths for edges with no declaration.
        for index, vertex in enumerate(ordered):
            properties = vertex.get("properties")
            edge = (index, (index + 1) % len(ordered))
            if (isinstance(properties, dict) and properties.get("is_road_frontage") is True
                    and edge not in declared_edges):
                raw.append({"start_vertex_index": edge[0], "end_vertex_index": edge[1],
                            "road_name": "ROAD FRONTAGE", "road_width_m": None})
    return [
        RoadFrontage(
            start_vertex_index=int(item.get("start_vertex_index", 0)),
            end_vertex_index=int(item.get("end_vertex_index", 1)),
            road_name=str(item.get("road_name", "Public Road")),
            road_width_m=float(item["road_width_m"]) if item.get("road_width_m") is not None else None,
            source_status=item.get("source_status"),
        )
        for item in raw
        if isinstance(item, dict)
    ]


def _parse_setback_rules(data: dict[str, Any]) -> SetbackRules:
    project = data.get("project", {})
    props = project.get("properties", {}) if isinstance(project, dict) else {}
    candidates = [("project.properties", props.get("setback_rules"))] if isinstance(props, dict) else []
    for index, vertex in enumerate(data.get("site_boundary_vertices", [])):
        properties = vertex.get("properties", {}) if isinstance(vertex, dict) else {}
        if isinstance(properties, dict):
            candidates.append((f"site_boundary_vertices[{index}].properties", properties.get("setback_rules")))
    declared: dict[str, float] = {}
    for owner, rules in candidates:
        if rules is None:
            continue
        if not isinstance(rules, dict):
            raise ValueError(f"SETBACK_SOURCE_INVALID: {owner}.setback_rules must be an object")
        for key in ("front_m", "rear_m", "left_m", "right_m"):
            if key not in rules:
                continue
            raw = rules[key]
            while isinstance(raw, dict) and "value" in raw:
                raw = raw["value"]
            try:
                number = float(raw) if not isinstance(raw, bool) else math.nan
            except (TypeError, ValueError, OverflowError) as error:
                raise ValueError(f"SETBACK_SOURCE_INVALID: {key} at {owner}") from error
            if not math.isfinite(number) or number < 0:
                raise ValueError(f"SETBACK_SOURCE_INVALID: {key} at {owner}")
            if key in declared and declared[key] != number:
                raise ValueError(f"SETBACK_SOURCE_CONFLICT: {key} at {owner}: {declared[key]} != {number}")
            declared[key] = number
    # Retain legacy missing-field behavior, not a verified source/compliance claim.
    # Every declared value wins over the legacy default, never over another owner.
    return SetbackRules(**declared)


def _parse_building_footprint(data: dict[str, Any]) -> list[tuple[float, float]]:
    """Compatibility projection; never join unordered or mixed-floor endpoints."""
    return legacy_vertices(build_site_footprint(data))


def _parse_room_boundary_vertices(data: dict[str, Any]) -> list[RoomBoundary]:
    """Parse room boundary vertices for site plan building footprint."""
    raw = data.get("room_boundary_vertices", [])
    if not isinstance(raw, list):
        return []
    return [
        RoomBoundary(
            x_m=safe_float(item.get("x_m", 0.0), 0.0),
            y_m=safe_float(item.get("y_m", 0.0), 0.0),
            vertex_order=int(item.get("vertex_order", 0)),
            room_id=str(item.get("room_id", "")),
        )
        for item in raw
    ]


def load_geometry(data: dict[str, Any] | None) -> GeometryData:
    """Extract all geometry data from a spec_json dict (or any dict).

    Args:
        data: A dict that may contain keys like ``floors``, ``walls``,
              ``roof_planes``, ``section_lines``, ``site_boundary_vertices``,
              ``structural_grids``, ``columns``, ``footings``, etc.

    Returns:
        GeometryData with parsed values (or empty defaults).
    """
    if data is None or not isinstance(data, dict):
        logger.warning("load_geometry received non-dict or None data — returning empty GeometryData")
        return GeometryData()

    planes = _parse_roof_planes(data)
    _assign_roof_boundaries(data, planes)
    _validate_roof_drainage_sources(planes)
    footprint = build_site_footprint(data)

    return GeometryData(
        floors=_parse_floors(data),
        walls=_parse_walls(data),
        openings=_parse_openings(data),
        roof_planes=planes,
        structural_grids=_parse_structural_grids(data),
        columns=_parse_columns(data),
        footings=_parse_footings(data),
        grade_beams=_parse_grade_beams(data),
        section_lines=_parse_section_lines(data),
        site_boundary=_parse_site_boundary(data),
        utility_meters=_parse_utility_meters(data),
        road_frontages=_parse_road_frontages(data),
        setback_rules=_parse_setback_rules(data),
        room_boundary_vertices=_parse_room_boundary_vertices(data),
        building_footprint_vertices=legacy_vertices(footprint),
        site_footprint=footprint,
    )


def _worst_status(statuses: list[Any]) -> str:
    """Return a fail-closed three-state status from raw DB row statuses."""
    canonical = aggregate_geometry_source_status(
        [{"status": status} for status in statuses]
    )
    if canonical == "engineer_verified":
        return "verified"
    if canonical in {
        "user_provided",
        "derived_preliminary",
        "profile_default",
        "calculated",
    }:
        return "preliminary"
    return "needs_data"


def _record_table_status(
    target: dict[str, str],
    table: str,
    rows: list[Any],
) -> None:
    """Record every loaded row, including absent or unknown status values."""
    if rows:
        target[table] = _worst_status(
            [getattr(row, "status", None) for row in rows]
        )


async def load_geometry_from_db(
    project_id: Any,
    design_run_id: Any,
    db_session: Any,
) -> GeometryData:
    """Load geometry from DB ORM rows (construction-grade path).

    Queries all ``geometry_runtime`` and ``bim_core`` tables for the given
    project and maps ORM rows to typed ``GeometryData`` dataclasses.

    Args:
        project_id: UUID of the project.
        design_run_id: UUID of the design run.
        db_session: Async database session.

    Returns:
        GeometryData populated from DB rows (never None).
    """
    from app.models.geometry_runtime import (
        RoomBoundaryVertex as RoomBoundaryVertexORM,
        WallSegment as WallSegmentORM,
        Opening as OpeningORM,
        RoofPlane as RoofPlaneORM,
        RoofPlaneBoundaryVertex as RoofPlaneBoundaryVertexORM,
        SiteBoundaryVertex as SiteBoundaryVertexORM,
        StructuralGrid as StructuralGridORM,
        StructuralColumn as StructuralColumnORM,
        Footing as FootingORM,
        GradeBeamORM,
        SectionLineORM,
        StairShaft,
        RiserZone,
        RouteVertex,
        ElectricalDevicePlacement,
        PlumbingFixturePlacement,
        PipeRoute,
    )
    from app.models.bim_core import Floor

    pid = uuid.UUID(str(project_id))
    did = uuid.UUID(str(design_run_id))
    db: AsyncSession = db_session

    # Track row statuses per table for source_status computation
    db_row_statuses: dict[str, str] = {}

    # ── 1. Floor levels ──────────────────────────────────────────────────────
    floor_result = await db.execute(
        select(Floor).where(Floor.project_id == pid).order_by(Floor.floor_number)
    )
    floor_rows = list(floor_result.scalars().all())
    _record_table_status(db_row_statuses, "floors", floor_rows)
    floors = [
        FloorLevel(
            floor_number=f.floor_number,
            name=f.name,
            z_top_mm=float(f.z_top_m * 1000) if f.z_top_m else float(f.floor_number - 1) * 3000.0,
            z_bottom_mm=float((f.z_top_m or Decimal("0")) * 1000 - (f.slab_thickness_m or Decimal("0.15")) * 1000),
            slab_thickness_mm=float((f.slab_thickness_m or Decimal("0.15")) * 1000),
        )
        for f in floor_rows
    ]

    # ── 2. WallSegments ──────────────────────────────────────────────────────
    ws_result = await db.execute(
        select(WallSegmentORM).where(
            WallSegmentORM.project_id == pid,
            or_(
                WallSegmentORM.design_run_id == did,
                WallSegmentORM.design_run_id.is_(None),
            ),
        )
    )
    wall_rows = list(ws_result.scalars().all())
    _record_table_status(db_row_statuses, "wall_segments", wall_rows)
    walls = [
        WallSegment(
            start_x_m=float(w.start_x_m), start_y_m=float(w.start_y_m),
            end_x_m=float(w.end_x_m), end_y_m=float(w.end_y_m),
            thickness_m=float(w.thickness_m), height_m=float(w.height_m),
            is_exterior=w.is_exterior,
        )
        for w in wall_rows
    ]

    # ── 3. Openings ──────────────────────────────────────────────────────────
    o_result = await db.execute(
        select(OpeningORM).where(
            OpeningORM.project_id == pid,
            or_(
                OpeningORM.design_run_id == did,
                OpeningORM.design_run_id.is_(None),
            ),
        )
    )
    opening_rows = list(o_result.scalars().all())
    _record_table_status(db_row_statuses, "openings", opening_rows)
    openings = [
        Opening(
            width_m=float(o.width_m), height_m=float(o.height_m),
            sill_height_m=float(o.sill_height_m),
            position_along_wall_m=float(o.position_along_wall_m),
            opening_type=o.opening_type,
        )
        for o in opening_rows
    ]

    # ── 4. RoofPlanes + RoofPlaneBoundaryVertices ────────────────────────────
    rp_result = await db.execute(
        select(RoofPlaneORM).where(
            RoofPlaneORM.project_id == pid,
            or_(
                RoofPlaneORM.design_run_id == did,
                RoofPlaneORM.design_run_id.is_(None),
            ),
        )
    )
    roof_rows = list(rp_result.scalars().all())
    _record_table_status(db_row_statuses, "roof_planes", roof_rows)

    rpbv_result = await db.execute(
        select(RoofPlaneBoundaryVertexORM).where(RoofPlaneBoundaryVertexORM.project_id == pid)
    )
    rpbv_rows = list(rpbv_result.scalars().all())
    _record_table_status(
        db_row_statuses,
        "roof_plane_boundary_vertices",
        rpbv_rows,
    )

    roof_planes = []
    for rp in roof_rows:
        plane_vertices = sorted(
            [v for v in rpbv_rows if v.roof_plane_id == rp.id],
            key=lambda v: v.vertex_order,
        )
        boundary = [(float(v.x_m), float(v.y_m), float(v.z_m or 0)) for v in plane_vertices]
        props = rp.properties or {}
        hydraulics = _validate_raw_roof_drainage(str(rp.id), props, boundary)
        if "drainage_layout" in props and not isinstance(props["drainage_layout"], dict):
            raise ValueError("ROOF_DRAINAGE_SOURCE: properties.drainage_layout: expected mapping")
        ds_raw = props.get("downspout_positions", [])
        downspouts = [(float(ds["x_m"]), float(ds["y_m"])) for ds in ds_raw if isinstance(ds, dict) and "x_m" in ds and "y_m" in ds]
        roof_planes.append(RoofPlane(
            plane_label=rp.plane_label,
            slope_deg=float(rp.slope_deg),
            slope_direction_deg=float(rp.slope_direction_deg),
            ridge_elevation_m=float(rp.ridge_elevation_m),
            eave_elevation_m=float(rp.eave_elevation_m),
            overhang_m=float(rp.overhang_m),
            material=rp.material or "metal_sheet",
            boundary_vertices=boundary,
            downspout_positions=downspouts,
            drainage_type=props.get("drainage_type", "gutter_downspout"),
            roof_type_code=str(rp.roof_type_code or "roof"),
            solved_geometry=deepcopy(props.get("solved_geometry")),
            edge_trim=deepcopy(props.get("edge_trim")),
            gaps=tuple(props.get("gaps") or ()),
            roof_plane_id=str(rp.id),
            drainage_layout=deepcopy(props.get("drainage_layout")),
            drainage_hydraulics=hydraulics,
        ))

    _validate_roof_drainage_sources(roof_planes)

    # ── 5. StructuralGrids ───────────────────────────────────────────────────
    sg_result = await db.execute(
        select(StructuralGridORM).where(StructuralGridORM.project_id == pid)
    )
    grid_rows = list(sg_result.scalars().all())
    _record_table_status(db_row_statuses, "structural_grids", grid_rows)
    structural_grids = [
        StructuralGrid(
            axis_label=g.axis_label,
            axis_direction=g.axis_direction,
            position_m=float(g.position_m),
        )
        for g in grid_rows
    ]

    # ── 6. StructuralColumns ─────────────────────────────────────────────────
    sc_result = await db.execute(
        select(StructuralColumnORM).where(StructuralColumnORM.project_id == pid)
    )
    col_rows = list(sc_result.scalars().all())
    _record_table_status(db_row_statuses, "columns", col_rows)
    columns = [
        GridColumn(
            column_label=c.column_label or f"C{i + 1}",
            x_m=float(c.x_m), y_m=float(c.y_m),
            section_width_m=float(c.section_width_m),
            section_depth_m=float(c.section_depth_m),
        )
        for i, c in enumerate(col_rows)
    ]

    # ── 7. Footings ──────────────────────────────────────────────────────────
    ft_result = await db.execute(
        select(FootingORM).where(FootingORM.project_id == pid)
    )
    ft_rows = list(ft_result.scalars().all())
    _record_table_status(db_row_statuses, "footings", ft_rows)
    footings = [
        Footing(
            footing_type_code=ft.footing_type_code or f"F{i + 1}",
            x_m=float(ft.x_m), y_m=float(ft.y_m),
            width_m=float(ft.width_m), length_m=float(ft.length_m),
            depth_m=float(ft.depth_m),
            bearing_capacity_kpa=float(ft.bearing_capacity_kpa or 150),
            soil_type=(ft.properties or {}).get("soil_type", "stiff_clay"),
            foundation_depth_m=(ft.properties or {}).get("foundation_depth_m", 1.5),
        )
        for i, ft in enumerate(ft_rows)
    ]

    # ── 8. GradeBeams ────────────────────────────────────────────────────────
    gb_result = await db.execute(
        select(GradeBeamORM).where(GradeBeamORM.project_id == pid)
    )
    gb_rows = list(gb_result.scalars().all())
    _record_table_status(db_row_statuses, "grade_beams", gb_rows)
    grade_beams = [
        GradeBeam(
            start_x_m=float(gb.start_x_m), start_y_m=float(gb.start_y_m),
            end_x_m=float(gb.end_x_m), end_y_m=float(gb.end_y_m),
            width_m=float(gb.width_m), height_m=float(gb.depth_m),
        )
        for gb in gb_rows
    ]

    # ── 9. SectionLines ──────────────────────────────────────────────────────
    sl_result = await db.execute(
        select(SectionLineORM).where(SectionLineORM.project_id == pid).order_by(SectionLineORM.section_id)
    )
    sl_rows = list(sl_result.scalars().all())
    _record_table_status(db_row_statuses, "section_lines", sl_rows)
    section_lines = [
        SectionLine(
            section_id=sl.section_id,
            start_x_m=float(sl.start_x_m), start_y_m=float(sl.start_y_m),
            end_x_m=float(sl.end_x_m), end_y_m=float(sl.end_y_m),
            view_direction=sl.view_direction,
        )
        for sl in sl_rows
    ]

    # ── 10. SiteBoundaryVertices ─────────────────────────────────────────────
    sbv_result = await db.execute(
        select(SiteBoundaryVertexORM)
        .where(SiteBoundaryVertexORM.project_id == pid)
        .order_by(SiteBoundaryVertexORM.vertex_order)
    )
    sbv_rows = list(sbv_result.scalars().all())
    _record_table_status(
        db_row_statuses,
        "site_boundary_vertices",
        sbv_rows,
    )
    site_boundary = [
        SiteVertex(
            x_m=float(v.x_m), y_m=float(v.y_m),
            is_road_frontage=(v.properties or {}).get("is_road_frontage", False),
        )
        for v in sbv_rows
    ]

    # ── 11. RoomBoundaryVertices ─────────────────────────────────────────────
    rbv_result = await db.execute(
        select(RoomBoundaryVertexORM)
        .where(RoomBoundaryVertexORM.project_id == pid)
        .order_by(RoomBoundaryVertexORM.room_id, RoomBoundaryVertexORM.vertex_order)
    )
    rbv_rows = list(rbv_result.scalars().all())
    _record_table_status(
        db_row_statuses,
        "room_boundary_vertices",
        rbv_rows,
    )
    room_boundary_vertices = [
        RoomBoundary(x_m=float(v.x_m), y_m=float(v.y_m), vertex_order=v.vertex_order, room_id=str(v.room_id))
        for v in rbv_rows
    ]

    # ── 12. Source-owned ground coverage, same parser as snapshot exports ────
    footprint = build_site_footprint({
        "floors": [{"id": str(row.id), "floor_number": row.floor_number} for row in floor_rows],
        "room_boundary_vertices": [{"id": str(row.id), "floor_id": str(row.floor_id),
            "room_id": str(row.room_id), "vertex_order": row.vertex_order,
            "is_arc_midpoint": bool(getattr(row, "is_arc_midpoint", False)),
            "x_m": float(row.x_m), "y_m": float(row.y_m)} for row in rbv_rows],
        "wall_segments": [{"id": str(row.id), "floor_id": str(row.floor_id),
            "start_x_m": float(row.start_x_m), "start_y_m": float(row.start_y_m),
            "end_x_m": float(row.end_x_m), "end_y_m": float(row.end_y_m),
            "is_exterior": bool(row.is_exterior)} for row in wall_rows],
    })

    # ── 13. Utility meters, road frontages, setback rules ────────────────────
    utility_meters: list[UtilityMeter] = []
    road_frontages = _parse_road_frontages({"site_boundary_vertices": [
        {"vertex_order": row.vertex_order, "properties": dict(row.properties or {})}
        for row in sbv_rows]})
    setback_rules = _parse_setback_rules({"site_boundary_vertices": [
        {"properties": dict(row.properties or {})} for row in sbv_rows]})

    # ── 14. ElectricalDevicePlacement (FIX 5: track presence only) ───────────
    ed_result = await db.execute(
        select(ElectricalDevicePlacement).where(ElectricalDevicePlacement.project_id == pid)
    )
    ed_rows = list(ed_result.scalars().all())
    _record_table_status(
        db_row_statuses,
        "electrical_device_placements",
        ed_rows,
    )

    # ── 15. PlumbingFixturePlacement (FIX 5: track presence only) ────────────
    pf_result = await db.execute(
        select(PlumbingFixturePlacement).where(PlumbingFixturePlacement.project_id == pid)
    )
    pf_rows = list(pf_result.scalars().all())
    _record_table_status(
        db_row_statuses,
        "plumbing_fixture_placements",
        pf_rows,
    )

    # ── 16. PipeRoute (FIX 5: track presence only) ───────────────────────────
    pr_result = await db.execute(
        select(PipeRoute).where(PipeRoute.project_id == pid)
    )
    pr_rows = list(pr_result.scalars().all())
    _record_table_status(db_row_statuses, "pipe_routes", pr_rows)

    # ── 17. StairShaft (FIX 5: track presence only) ──────────────────────────
    ss_result = await db.execute(
        select(StairShaft).where(StairShaft.project_id == pid)
    )
    ss_rows = list(ss_result.scalars().all())
    _record_table_status(db_row_statuses, "stair_shafts", ss_rows)

    # ── 18. RiserZone (FIX 5: track presence only) ───────────────────────────
    rz_result = await db.execute(
        select(RiserZone).where(RiserZone.project_id == pid)
    )
    rz_rows = list(rz_result.scalars().all())
    _record_table_status(db_row_statuses, "riser_zones", rz_rows)

    # ── 19. RouteVertex (FIX 5: track presence only) ─────────────────────────
    rv_result = await db.execute(
        select(RouteVertex).where(RouteVertex.project_id == pid)
    )
    rv_rows = list(rv_result.scalars().all())
    _record_table_status(db_row_statuses, "route_vertices", rv_rows)

    # ── Compute overall source_status from all tracked statuses ──────────────
    worst = "verified"
    for _, status in db_row_statuses.items():
        worst = _worst_status([worst, status])
    source_status = worst

    logger.info(
        "load_geometry_from_db: project=%s run=%s — loaded %d floors, %d walls, "
        "%d openings, %d roof_planes, %d grids, %d columns, %d footings, "
        "%d grade_beams, %d section_lines, %d site_vertices, %d room_vertices "
        "— source_status=%s, tracked_tables=%d",
        pid, did,
        len(floors), len(walls), len(openings), len(roof_planes),
        len(structural_grids), len(columns), len(footings),
        len(grade_beams), len(section_lines), len(site_boundary),
        len(room_boundary_vertices),
        source_status, len(db_row_statuses),
    )

    return GeometryData(
        floors=floors,
        walls=walls,
        openings=openings,
        roof_planes=roof_planes,
        structural_grids=structural_grids,
        columns=columns,
        footings=footings,
        grade_beams=grade_beams,
        section_lines=section_lines,
        site_boundary=site_boundary,
        utility_meters=utility_meters,
        road_frontages=road_frontages,
        setback_rules=setback_rules,
        room_boundary_vertices=room_boundary_vertices,
        building_footprint_vertices=legacy_vertices(footprint),
        site_footprint=footprint,
        source_status=source_status,
        db_row_statuses=db_row_statuses,
        is_db_backed=True,
    )


def load_geometry_from_fixture(fixture_path: str) -> GeometryData:
    """Load geometry data from a JSON fixture file (for tests).

    Args:
        fixture_path: Absolute or relative path to a JSON fixture file.

    Returns:
        GeometryData with parsed values (or empty defaults on error).
    """
    try:
        with open(fixture_path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("load_geometry_from_fixture: %s — returning empty GeometryData", exc)
        return GeometryData()
    return load_geometry(data)
