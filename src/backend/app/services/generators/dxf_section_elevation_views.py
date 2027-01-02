"""Source-driven section and elevation contributors for the DXF package.

The functions in this module project the canonical drawing handoff into
editable model-space entities. They do not infer room programs or engineering
values, and every derived profile remains explicitly preliminary.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import asdict
from typing import Any

from app.services.calculators.stair_access import validate_stair_passage_drawing_sources
from app.services.calculators.vehicle_opening_source import (
    validate_cased_opening_sources,
    validate_vehicle_opening_sources,
)
from app.services.generators.architectural_plan_geometry import (
    SectionOpeningProfile,
    ELEVATION_SPAN_LANES,
    ElevationFacade,
    elevation_dimension_sources,
    elevation_facades,
    elevation_opening_spans,
    elevation_region_rings,
    elevation_storey_projection,
    elevation_wall_heights,
    section_slab_projection,
    section_wall_head_bounds,
    section_wall_projection,
)
from app.services.generators.base import (
    DXFFloorInput,
    DXFFootingInput,
    DXFRoofInput,
    DXFSectionLineInput,
    DXFSiteBoundaryInput,
)
from app.services.generators.ceiling_finish_model import (
    CeilingFinish,
    finish_levels,
    finish_surface,
    read_ceiling_finish,
)
from app.services.generators.drawing_conventions import (
    APPID_SCAFFOLD,
    elevation_dimstyle_attributes,
    xdata_strings,
)
from app.services.generators.drawing_orientation import resolve_drawing_orientation
from app.services.generators.dxf_architectural_views import ArchitecturalSheetView
from app.services.generators.geometry_loader import validate_frozen_roof_geometry
from app.services.generators.opening_assembly_geometry import (
    GLAZING_GRAY,
    RECESS_GRAY,
    SECTION_ASSEMBLY_GAP,
    SECTION_RECIPE_VERSION,
    opening_facade_detail,
    opening_section_detail,
)
from app.services.generators.opening_assembly_geometry import (
    RECIPE_VERSION as OPENING_RECIPE_VERSION,
)
from app.services.generators.roof_drainage_model import plane_roof_gap_assessment
from app.services.generators.roof_sheet_review import review_text, roof_sheet_review
from app.services.generators.roof_material_presentation import (
    RECIPE_VERSION as ROOF_RECIPE_VERSION,
)
from app.services.generators.roof_material_presentation import (
    ParapetSolid,
    cut_parapet_section,
    make_roof_covering_hatch,
    project_parapet_elevation,
    roof_covering_recipe,
    roof_edge_trim_projection,
    roof_elevation_projection,
    transform_roof_covering_hatch,
)
from app.services.generators.roof_structure_model import (
    ELEVATION_AXIS_LEGEND,
    ELEVATION_AXIS_MARKER,
    SECTION_AXIS_LEGEND,
    SECTION_AXIS_MARKER,
    Axis2,
    RoofStructureLayout,
    cut_roof_member_axis,
    project_roof_member_elevation,
    validate_roof_structure_layout,
)
from app.services.generators.roof_structure_model import (
    SOURCE_PATH as ROOF_STRUCTURE_SOURCE_PATH,
)
from app.services.generators.section_dimensions import (
    LEVEL_LABEL_GAP_MM,
    UPRIGHT_KINDS,
    SectionDimension,
    grid_dimensions,
    grid_stations,
    level_dimensions,
    section_levels,
    vehicle_clearance,
    vehicle_dimension,
)
from app.services.generators.section_foundations import (
    NO_FOUNDATION_NOTE,
    SectionFoundation,
    section_foundations,
)
from app.services.generators.section_roof_closure import (
    gable_closure_cuts,
    landing_level_marks,
    roof_slope_marks,
)
from app.services.generators.stair_presentation import (
    section_stair_body_cuts,
    section_stair_edges,
    validate_stair_surfaces,
)
from app.services.generators.terrace_projection import (
    TerracePart,
    elevation_span_policy,
    entry_elevation,
    terrace_elevation,
    terrace_section,
    visible_arcs,
)
from ezdxf import bbox
from ezdxf.entities import DXFGraphic
from ezdxf.enums import TextEntityAlignment
from ezdxf.layouts import Modelspace
from ezdxf.math import Matrix44, Vec2
from shapely import get_parts, line_merge
from shapely.affinity import translate
from shapely.geometry import LineString, Polygon, box
from shapely.geometry.base import BaseGeometry


def _value(item: object, key: str, default: object = None) -> object:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _number(value: object, default: float = 0.0) -> float:
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return default
    return default


def _room_points(room: object) -> list[tuple[float, float]]:
    raw = _value(room, "boundary_vertices", [])
    points: list[tuple[float, float]] = []
    if isinstance(raw, Iterable) and not isinstance(raw, (str, bytes)):
        for point in raw:
            if isinstance(point, dict):
                points.append(
                    (
                        _number(point.get("x_mm", point.get("x"))),
                        _number(point.get("y_mm", point.get("y"))),
                    )
                )
            elif isinstance(point, (list, tuple)) and len(point) >= 2:
                points.append((_number(point[0]), _number(point[1])))
    if len(points) >= 3:
        return points
    width_m = _number(_value(room, "width_m", _value(room, "width")))
    length_m = _number(_value(room, "length_m", _value(room, "length")))
    if width_m <= 0 or length_m <= 0:
        return []
    x = _number(_value(room, "x")) * 1000.0
    y = _number(_value(room, "y")) * 1000.0
    return [
        (x, y),
        (x + width_m * 1000.0, y),
        (x + width_m * 1000.0, y + length_m * 1000.0),
        (x, y + length_m * 1000.0),
    ]


def _wall_points(wall: object) -> tuple[tuple[float, float], tuple[float, float]]:
    return (
        (
            _number(_value(wall, "start_x_mm")),
            _number(_value(wall, "start_y_mm")),
        ),
        (
            _number(_value(wall, "end_x_mm")),
            _number(_value(wall, "end_y_mm")),
        ),
    )


def _cross(
    first: tuple[float, float],
    second: tuple[float, float],
) -> float:
    return first[0] * second[1] - first[1] * second[0]


def _projection_distance(
    point: tuple[float, float],
    origin: tuple[float, float],
    unit: tuple[float, float],
) -> float:
    return (point[0] - origin[0]) * unit[0] + (point[1] - origin[1]) * unit[1]


def _distance_to_line(
    point: tuple[float, float],
    origin: tuple[float, float],
    unit: tuple[float, float],
) -> float:
    return abs((point[0] - origin[0]) * unit[1] - (point[1] - origin[1]) * unit[0])


def _status(values: Iterable[str]) -> str:
    classes = {str(value or "needs_data").casefold() for value in values}
    if classes and classes <= {"verified", "engineer_verified"}:
        return "verified"
    if "needs_data" in classes or "unknown" in classes:
        return "needs_data"
    return "preliminary"


_ELEVATION_GAP_NOTE_MARKERS = frozenset({
    "ELEVATION_DETAIL_GAP", "ELEVATION_FASCIA_GAP", "ELEVATION_STOREY_GAP",
    "ELEVATION_ROOF_GAP", "ELEVATION_ROOF_MATERIAL_GAP",
    "ELEVATION_ROOF_SOURCE_GAP",
    "ELEVATION_ROOF_MEMBER_LEGEND",
})


def fit_elevation_gap_notes(entities: Iterable[Any], scale: float) -> None:
    """Keep every source warning below one facade using its measured ink bounds."""
    _fit_source_note_rail(entities, scale, _ELEVATION_GAP_NOTE_MARKERS, "Elevation")


def fit_elevation_dimension_lanes(entities: Iterable[Any], scale: float) -> None:
    """Fit annotation lanes only;source definition endpoints remain immutable."""
    for entity in entities:
        if entity.dxftype() != "DIMENSION" or not entity.has_xdata(APPID_SCAFFOLD):
            continue
        values = {str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD) if tag.code == 1000}
        if "ELEVATION_DIMENSION" not in values:
            continue
        style_name = f"SCAFFOLD-DIM-ELEV-1-{int(scale)}"
        if style_name not in entity.doc.dimstyles:
            entity.doc.dimstyles.new(style_name,
                dxfattribs={**elevation_dimstyle_attributes(int(scale)), "dimtxsty": "Standard"})
        entity.dxf.dimstyle = style_name
        first = entity.dxf.defpoint2
        if "dimension_kind=wall_span" in values:
            lane = next((mm for name, mm in ELEVATION_SPAN_LANES.items() if f'dimension_lane_policy={name}' in values), 8)
            entity.dxf.defpoint = (first.x, first.y-lane*scale, 0)
        else:
            lane = 16 if "dimension_kind=wall_height" in values else 8
            entity.dxf.defpoint = (first.x-lane*scale, first.y, 0)
        entity.render()


def fit_section_gap_notes(entities: Iterable[Any], scale: float, *, minimum_model_height_mm: float = 0.) -> None:
    """Reserve separate measured rows for source gaps and projection captions."""
    _fit_source_note_rail(entities, scale, frozenset({
        "SECTION_SLAB_GAP", "SECTION_OPENING_ASSEMBLY_GAP",
        "SECTION_STAIR_COORDINATION_GAP", "SECTION_NOTE",
        "SECTION_ROOF_SOURCE_GAP",
        "SECTION_ROOF_MEMBER_LEGEND",
    }), "Section", minimum_model_height_mm=minimum_model_height_mm)


def _fit_source_note_rail(
    entities: Iterable[Any], scale: float, note_markers: frozenset[str], context: str,
    *, minimum_model_height_mm: float = 0.,
) -> None:
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError(f"{context} warning rail requires a positive paper scale")
    if not math.isfinite(minimum_model_height_mm) or minimum_model_height_mm < 0:
        raise ValueError(f"{context} warning rail requires a finite nonnegative model height")
    rows = list(entities)

    def markers(entity: Any) -> set[str]:
        try:
            return {str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD) if tag.code == 1000}
        except ValueError:
            return set()

    notes = [entity for entity in rows if entity.dxftype() in {"TEXT", "MTEXT"}
             and markers(entity) & note_markers]
    if not notes:
        return
    geometry = [entity for entity in rows if entity.dxftype() not in {"TEXT", "MTEXT"}]
    extents = bbox.extents(geometry, fast=False)
    if not extents.has_data:
        raise ValueError(f"{context} source warnings have no geometry anchor")
    left, top = extents.extmin.x, extents.extmin.y - 4.0 * scale
    # Sorting does not use transient handles or input enumeration order.
    notes.sort(key=lambda entity: (sorted(markers(entity) & note_markers),
        sorted(tag for tag in markers(entity) if tag.startswith((
            "roof_plane_id=", "floor_id=", "opening_id=", "footing_id=", "stair_id="))),
        entity.dxf.text if entity.dxftype() == "TEXT" else entity.plain_text()))
    for entity in notes:
        if entity.dxftype() == "TEXT":
            entity.dxf.height = max(2.5 * scale, minimum_model_height_mm)
            entity.dxf.rotation = 0
            entity.set_placement(Vec2(left, top))
        else:
            entity.dxf.char_height = max(2.5 * scale, minimum_model_height_mm)
            entity.set_location(Vec2(left, top), rotation=0)
        measured = bbox.extents([entity], fast=False)
        if not measured.has_data or not all(math.isfinite(value) for value in (
            measured.extmin.x, measured.extmin.y, measured.extmax.x, measured.extmax.y,
        )):
            raise ValueError(f"{context} source warning has no measurable font bounds")
        entity.translate(left - measured.extmin.x, top - measured.extmax.y, 0)
        top -= measured.extmax.y - measured.extmin.y + 1.5 * scale


def _add_rectangle(
    msp: Modelspace,
    bounds: tuple[float, float, float, float],
    *,
    layer: str,
    xdata: list[tuple[int, str]],
) -> None:
    min_x, min_y, max_x, max_y = bounds
    entity = msp.add_lwpolyline(
        [(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y)],
        close=True,
        dxfattribs={"layer": layer},
    )
    entity.set_xdata(APPID_SCAFFOLD, xdata)
    markers = {value for code, value in xdata if code == 1000}
    cut_kind = next((kind for kind in ("SECTION_WALL", "SECTION_SLAB", "SECTION_BEAM") if kind in markers), None)
    if cut_kind is not None:
        # Generic cut material, not a claim about priced wall/slab composition.
        if "A-WALL-HATCH" not in msp.doc.layers:
            msp.doc.layers.new("A-WALL-HATCH", dxfattribs={"color": 7, "lineweight": 0})
        hatch = msp.add_hatch(color=256, dxfattribs={"layer": "A-WALL-HATCH"})
        hatch.paths.add_polyline_path(
            [(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y)],
            is_closed=True,
        )
        hatch.set_xdata(APPID_SCAFFOLD, [
            (code, f"{cut_kind}_POCHE" if value == cut_kind else value)
            for code, value in xdata
        ] + [(1000, "graphic_recipe=generic_cut_poche/1")])


def _draw_terrace_parts(
    msp: Modelspace, patches: Iterable[tuple[TerracePart, BaseGeometry]], *, x: float, y: float,
    layout: str, audit_tag: str, source_refs: list[str], direction: str = "",
) -> int:
    marker = "ELEVATION_TERRACE_GUARD" if direction else "SECTION_TERRACE_GUARD"
    count = 0
    for part, patch in patches:
        if part.source_id not in source_refs:
            source_refs.append(part.source_id)
        for ring, _ in elevation_region_rings(patch):
            ink = msp.add_lwpolyline([(x + u, y + v) for u, v in ring], close=True,
                dxfattribs={"layer": "A-ELEV", "lineweight": 13 if part.style == "glass" else 25})
            ink.set_xdata(APPID_SCAFFOLD, xdata_strings(marker, f"sheet_layout={layout}",
                f"direction={direction}", f"guard_code={part.code}", f"opening_id={part.source_id}",
                f"floor_id={part.floor_id}", f"part={part.style}", "source_ref=guards_v2",
                "source_status=derived_preliminary", audit_tag))
            count += 1
    return count


def _draw_entry_parts(
    msp: Modelspace, scene: dict[str, Any] | None, facade: ElevationFacade, *, x: float, y: float, audit_tag: str,
) -> int:
    count = 0
    for code, source_id, region in entry_elevation(scene, facade):
        for ring, _ in elevation_region_rings(region):
            ink = msp.add_lwpolyline([(x + u, y + v) for u, v in ring], close=True,
                                     dxfattribs={"layer": "A-ELEV", "lineweight": 25})
            ink.set_xdata(APPID_SCAFFOLD, xdata_strings("ELEVATION_ENTRY_STAIR", f"sheet_layout=ELEV-{facade.direction}",
                f"direction={facade.direction}", f"part_code={code}", f"model_id={source_id}",
                "source_status=derived_preliminary", audit_tag))
            count += 1
    return count


def _draw_parapet_regions(
    msp: Modelspace, patches: list[tuple[str, Polygon]], *, x: float, y: float,
    layout: str, audit_tag: str, direction: str = "",
) -> int:
    view = "ELEVATION" if direction else "SECTION"
    for part, patch in patches:
        rings = [list(ring.coords)[:-1] for ring in (patch.exterior, *patch.interiors)]
        shifted = [[(x+u, y+v) for u, v in ring] for ring in rings]
        shade = 0xE6E6E6 if part == "wall" else 0x8A8A8A
        fill = msp.add_hatch(dxfattribs={"layer": "A-ROOF-EDGE", "true_color": shade})
        tags = xdata_strings(
            f"{view}_PARAPET", f"sheet_layout={layout}", f"part={part}",
            f"direction={direction}" if direction else "", audit_tag,
        )
        fill.set_xdata(APPID_SCAFFOLD, tags)
        for index, ring in enumerate(shifted):
            fill.paths.add_polyline_path(ring, is_closed=True, flags=1 if index == 0 else 0)
            edge = msp.add_lwpolyline(ring, close=True,
                dxfattribs={"layer": "A-ROOF-EDGE", "true_color": 0x4A4A4A})
            edge.set_xdata(APPID_SCAFFOLD, tags)
    return sum(2 + len(patch.interiors) for _, patch in patches)


def _frozen_roof_models(roof: DXFRoofInput | None) -> tuple[tuple[dict[str, Any], dict[str, Any]], ...]:
    if roof is None or not roof.planes:
        return ()
    if not any("solved_geometry" in plane.get("properties", {}) for plane in roof.planes):
        return ()
    models = []
    for plane in roof.planes:
        properties = plane.get("properties", {})
        if "solved_geometry" not in properties:
            raise ValueError("Mixed frozen and legacy roof geometry needs engineer input")
        models.append((plane, validate_frozen_roof_geometry(properties["solved_geometry"], plane["vertices"])))
    return tuple(models)


def _roof_levels(roof: DXFRoofInput | None) -> tuple[float, float] | None:
    frozen = _frozen_roof_models(roof)
    if frozen:
        return (min(solved["eave_elevation_mm"] for _plane, solved in frozen),
                max(solved["ridge_elevation_mm"] for _plane, solved in frozen))
    if roof is None or not roof.planes:
        return None
    eaves = [
        _number(plane.get("eave_elevation_mm"))
        for plane in roof.planes
        if _number(plane.get("eave_elevation_mm")) > 0
    ]
    ridges = [
        _number(plane.get("ridge_elevation_mm"))
        for plane in roof.planes
        if _number(plane.get("ridge_elevation_mm")) > 0
    ]
    if not eaves or not ridges:
        return None
    return min(eaves), max(ridges)


def _roof_face_cuts(face: dict[str, Any], start: tuple[float, float],
                    unit: tuple[float, float], length: float) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Intersect the source face with the finite cut, retaining separate spans."""
    vertices = face["vertices_mm"]
    local = []
    for x,y,_ in vertices:
        transverse = _cross((x-start[0],y-start[1]), unit)
        local.append((_projection_distance((x,y), start, unit),
                      0. if abs(transverse) <= 1e-7 else transverse))
    region = Polygon(local)
    if not region.is_valid or region.area <= 1e-7:
        raise ValueError(f"Roof cut has invalid face polygon: {face['id']}")
    intersection = line_merge(region.intersection(LineString([(0.,0.),(length,0.)])))
    if intersection.is_empty:
        return []
    x,y,z = vertices[0]
    nx,ny,nz = face["normal"]
    if nz <= 0 or not all(math.isfinite(v) for v in (nx,ny,nz)):
        raise ValueError(f"Roof cut has invalid plane normal: {face['id']}")

    def point_at(distance: float) -> tuple[float, float]:
        rise = (nx*(start[0]+distance*unit[0]-x)+ny*(start[1]+distance*unit[1]-y))/nz
        return distance, z-rise

    spans = sorted((part.bounds[0],part.bounds[2]) for part in get_parts(intersection)
                   if isinstance(part, LineString) and part.length > 1e-7)
    return [(point_at(left),point_at(right)) for left,right in spans]


def _draw_frozen_roof_edges(msp: Modelspace, plane: dict[str, Any], solved: dict[str, Any],
                            edges: Iterable[tuple[tuple[float, float], tuple[float, float]]],
                            *, offset_x: float, offset_y: float, marker: str,
                            layout_name: str, audit_tag: str, extra: str = "") -> int:
    seen = set()
    count = 0
    for first, second in edges:
        if math.dist(first, second) <= 1e-7:
            continue
        key = tuple(sorted((tuple(round(value, 6) for value in first), tuple(round(value, 6) for value in second))))
        if key in seen:
            continue
        seen.add(key)
        entity = msp.add_lwpolyline([(first[0]+offset_x, first[1]+offset_y),
                                    (second[0]+offset_x, second[1]+offset_y)], dxfattribs={"layer": "A-ROOF"})
        entity.set_xdata(APPID_SCAFFOLD, xdata_strings(
            marker, f"sheet_layout={layout_name}", f"roof_plane_id={plane.get('id', plane.get('label', 'roof'))}",
            f"geometry_sha256={solved['geometry_sha256']}", f"roof_family={solved['roof_family']}",
            "source_status=derived_preliminary", extra, audit_tag,
        ))
        count += 1
    return count


def _draw_roof_source_gaps(
    msp: Modelspace, plane: dict[str, Any], solved: dict[str, Any], *,
    layout_name: str, marker: str, offset_x: float, offset_y: float, audit_tag: str,
    frame_report: dict[str, Any] | None = None,
    structure: RoofStructureLayout | None = None,
) -> int:
    gaps = plane["properties"].get("gaps", [])
    if not isinstance(gaps, (list, tuple)) or any(not isinstance(code, str) or not code.strip() for code in gaps):
        raise ValueError("Roof source gap codes must be nonempty strings")
    codes, hydraulics = plane_roof_gap_assessment(plane, gaps, frame_report)
    review = roof_sheet_review(plane, hydraulics, structure)
    draft_tags = (f"draft_sha256={review['draft_sha256']}",) if review else ()
    plane_id = str(plane.get("id", plane.get("label", "roof")))
    for code in codes:
        text = review_text(review, code, code.replace("_", " "))
        note = msp.add_text(text, dxfattribs={"layer": "A-ANNO", "height": 150.0})
        note.set_placement(Vec2(offset_x, offset_y - 500.0))
        note.set_xdata(APPID_SCAFFOLD, xdata_strings(
            marker, f"sheet_layout={layout_name}", f"roof_plane_id={plane_id}",
            f"geometry_sha256={solved['geometry_sha256']}", f"gap_code={code}",
            "source_table=scaffold.roof_planes.properties.gaps", f"source_id={plane_id}",
            "source_status=needs_engineer_input", *draft_tags, audit_tag,
        ))
    return len(codes)


def _draw_projected_roof_member_axis(
    msp: Modelspace, structure: RoofStructureLayout, index: int, axis: Axis2, *,
    offset_x: float, offset_y: float, marker: str, layout_name: str, audit_tag: str,
) -> None:
    a, b = ((x+offset_x, z+offset_y, 0.) for x, z in axis)
    attributes = {"layer": "A-ROOF", "color": 7, "lineweight": 13}
    entity: DXFGraphic
    if a == b:
        entity = msp.add_point(a, dxfattribs=attributes)
    else:
        entity = msp.add_line(a, b, dxfattribs={**attributes, "linetype": "DASHED"})
    entity.set_xdata(APPID_SCAFFOLD, xdata_strings(
        marker, f"sheet_layout={layout_name}", f"roof_plane_id={structure.roof_plane_id}",
        f"roof_member_id={structure.members[index].id}", f"geometry_sha256={structure.roof_geometry_sha256}",
        f"structure_layout_sha256={structure.layout_sha256}",
        f"source_path={ROOF_STRUCTURE_SOURCE_PATH}.members[{index}]",
        "projection_status=axis_cut_only" if marker == SECTION_AXIS_MARKER else "projection_status=hidden_reference",
        f"direction={layout_name.removeprefix('ELEV-')}" if marker == ELEVATION_AXIS_MARKER else "",
        ("source_status=derived_preliminary" if structure.members[index].evidence_ref.startswith("draft_design:")
         else "source_status=explicit_design_input"), audit_tag,
    ))


def _draw_roof_member_legend(msp: Modelspace, layout: str, audit_tag: str, *, section: bool) -> None:
    note = msp.add_text(SECTION_AXIS_LEGEND if section else ELEVATION_AXIS_LEGEND,
                        dxfattribs={"layer": "A-ANNO", "height": 150.0})
    note.set_xdata(APPID_SCAFFOLD, xdata_strings(
        "SECTION_ROOF_MEMBER_LEGEND" if section else "ELEVATION_ROOF_MEMBER_LEGEND",
        f"sheet_layout={layout}", "source_status=derived_preliminary", audit_tag,
    ))


def section_framing_sources(spec: dict[str, Any]) -> list[dict[str, Any]]:
    architecture = spec.get("architecture_geometry") or spec.get("_architecture_geometry_snapshot") or {}
    ancillary = architecture.get("ancillary_geometry") or {}
    # A Run without a designed roof frame has no ring beam to cut, so its section stays as it was.
    rings = (ancillary.get("roof_structure_v2") or {}).get("ring_beams") or []
    return [*(ancillary.get("beams_v2") or []), *({
        "id": f"roof_structure_v2:{ring['code']}", "beam_code": ring["code"], "over_walls": True,
        **{f"{end}_{axis}_m": ring[f"{end}_mm"][index] / 1000 for end in ("start", "end") for index, axis in enumerate("xy")},
        "width_m": ring["design"]["width_mm"] / 1000, "depth_m": ring["design"]["depth_mm"] / 1000,
        "top_z_m": ring["top_mm"] / 1000,
    } for ring in rings)]


def section_grid_sources(spec: dict[str, Any]) -> list[dict[str, Any]]:
    architecture = spec.get("architecture_geometry") or spec.get("_architecture_geometry_snapshot") or {}
    ancillary = architecture.get("ancillary_geometry") or {}
    return ancillary.get("structural_grids_v2") or ancillary.get("structural_grids") or []


def _draw_section_grid(
    msp: Modelspace, rows: list[dict[str, Any]], section: DXFSectionLineInput,
    cut_length: float, *, start: tuple[float, float], unit: tuple[float, float],
    offset_x: float, ground_y: float, bubble_y: float, audit_tag: str,
) -> int:
    crossings: dict[float, list[dict[str, Any]]] = {}
    for row in rows:
        axis = row.get("axis_direction")
        if axis not in {"X", "Y"} or not str(row.get("axis_label") or "").strip():
            continue
        coordinate = 0 if axis == "X" else 1
        if abs(unit[coordinate]) <= 1e-8:
            continue
        station = (float(row["position_m"]) * 1000 - start[coordinate]) / unit[coordinate]
        if math.isfinite(station) and -1e-6 <= station <= cut_length + 1e-6:
            crossings.setdefault(round(max(0.0, min(cut_length, station)), 3), []).append(row)
    for station, axes in sorted(crossings.items()):
        x = offset_x + station
        names = "/".join(sorted({str(row["axis_label"]) for row in axes}))
        radius = max(185.0, 82.0 * len(names))
        tags = xdata_strings(
            "SECTION_GRID", f"sheet_layout=SECTION-{section.section_id}", f"section_id={section.section_id}",
            f"station_mm={station:g}", *(f"grid_id={row['id']}" for row in axes), audit_tag,
        )
        leader = msp.add_line((x, ground_y), (x, bubble_y + radius), dxfattribs={"layer": "A-GRID"})
        bubble = msp.add_circle((x, bubble_y), radius=radius, dxfattribs={"layer": "A-GRID"})
        label = msp.add_text(names, dxfattribs={"layer": "A-GRID", "height": 145.0})
        label.set_placement(Vec2(x, bubble_y - 68.0), align=TextEntityAlignment.CENTER)
        for entity in (leader, bubble, label):
            entity.set_xdata(APPID_SCAFFOLD, tags)
    return 3 * len(crossings)


def _draw_section_dimensions(
    msp: Modelspace, rows: list[SectionDimension], section: DXFSectionLineInput,
    *, x: float, y: float, lanes: dict[str, float], audit_tag: str, label_offset: float = 150.0,
) -> int:
    """Draw measured spans as editable lines with end ticks and a value in metres.

    Grid spans run along the cut below the bubbles. Level steps run up the right side
    and a vehicle clearance stands under the member that limits it.
    """
    count = 0
    tick = 90.0
    for index, row in enumerate(rows):
        lane = lanes[row.kind]
        upright = row.kind in UPRIGHT_KINDS
        ends = [Vec2(lane, y + mark) if upright else Vec2(x + mark, lane) for mark in (row.first_mm, row.second_mm)]
        tags = (f"sheet_layout=SECTION-{section.section_id}", f"section_id={section.section_id}",
                f"dimension_kind={row.kind}", f"dimension_index={index}",
                f"first_mm={row.first_mm:g}", f"second_mm={row.second_mm:g}",
                "source_status=derived_preliminary", audit_tag)
        lines = [("SECTION_DIMENSION", ends[0], ends[1])]
        lines.extend(("SECTION_DIMENSION_TICK", end - Vec2(tick, tick), end + Vec2(tick, tick)) for end in ends)
        for marker, first, second in lines:
            line = msp.add_line(first, second, dxfattribs={"layer": "A-ANNO"})
            line.set_xdata(APPID_SCAFFOLD, xdata_strings(marker, *tags))
        label = msp.add_text(row.text, dxfattribs={"layer": "A-ANNO", "height": 150.0})
        if upright:
            label.set_placement(Vec2(lane + label_offset, y + row.middle_mm - 100.0), align=TextEntityAlignment.LEFT)
        else:
            label.set_placement(Vec2(x + row.middle_mm, lane + 60.0), align=TextEntityAlignment.CENTER)
        label.set_xdata(APPID_SCAFFOLD, xdata_strings("SECTION_DIMENSION_LABEL", *tags))
        count += 4
    return count


def _level_text(level_mm: float) -> str:
    """Two decimals in metres, or three where the level is not a whole 10 mm."""
    return f"{level_mm / 1000:+.{2 if abs(level_mm / 10 - round(level_mm / 10)) < 1e-6 else 3}f}"


def _draw_section_level_label(
    msp: Modelspace, text: str, marker: str, section: DXFSectionLineInput,
    *, x: float, y: float, level_mm: float, audit_tag: str,
) -> int:
    label = msp.add_text(text, dxfattribs={"layer": "A-ANNO", "height": 150.0})
    label.set_placement(Vec2(x - 300.0, y), align=TextEntityAlignment.BOTTOM_RIGHT)
    label.set_xdata(APPID_SCAFFOLD, xdata_strings(
        marker, f"sheet_layout=SECTION-{section.section_id}", f"section_id={section.section_id}",
        f"level_z_mm={level_mm:g}", audit_tag))
    return 1


def _draw_section_mark(
    msp: Modelspace, text: str, marker: str, section: DXFSectionLineInput, position: tuple[float, float], *source: str,
) -> int:
    label = msp.add_text(text, dxfattribs={"layer": "A-ANNO", "height": 150.0})
    label.set_placement(Vec2(position), align=TextEntityAlignment.CENTER)
    label.set_xdata(APPID_SCAFFOLD, xdata_strings(
        marker, f"sheet_layout=SECTION-{section.section_id}", f"section_id={section.section_id}", *source))
    return 1


def _draw_section_roof_closure(
    msp: Modelspace, plane: dict[str, Any], solved: dict[str, Any], cuts: list[Any], section: DXFSectionLineInput,
    *, x: float, y: float, audit_tag: str,
) -> int:
    """Close the cut gable walls up to the roof and print the slope of each cut roof face."""
    plane_tag = f"roof_plane_id={plane.get('id', plane.get('label', 'roof'))}"
    count = 0
    for wall_id, contour in gable_closure_cuts(
        plane, solved, (section.start_x_mm, section.start_y_mm), (section.end_x_mm, section.end_y_mm),
    ):
        points = [(x + station, y + z) for station, z in contour]
        tags = (f"sheet_layout=SECTION-{section.section_id}", f"section_id={section.section_id}", plane_tag,
                f"gable_wall_id={wall_id}", "source_status=derived_preliminary", audit_tag)
        outline = msp.add_lwpolyline(points, close=True, dxfattribs={"layer": "A-WALL"})
        outline.set_xdata(APPID_SCAFFOLD, xdata_strings("SECTION_GABLE_WALL", *tags))
        if "A-WALL-HATCH" not in msp.doc.layers:
            msp.doc.layers.new("A-WALL-HATCH", dxfattribs={"color": 7, "lineweight": 0})
        fill = msp.add_hatch(color=256, dxfattribs={"layer": "A-WALL-HATCH"})
        fill.paths.add_polyline_path(points, is_closed=True)
        fill.set_xdata(APPID_SCAFFOLD, xdata_strings(
            "SECTION_GABLE_WALL_POCHE", *tags, "graphic_recipe=generic_cut_poche/1"))
        count += 2
    slope = float(solved["inputs"]["slope_deg"])
    for station, z, text in roof_slope_marks(cuts, slope):
        # Clear the rising roof line at half the text width, at the largest supported print size.
        rise = 120.0 + 110.0 * len(text) * math.tan(math.radians(slope))
        count += _draw_section_mark(msp, text, "SECTION_ROOF_SLOPE", section, (x + station, y + z + rise),
                                    plane_tag, f"station_mm={station:g}", f"slope_deg={slope:g}", audit_tag)
    return count


def _draw_section_open_room(
    msp: Modelspace, room: dict[str, Any], floor: DXFFloorInput, section: DXFSectionLineInput,
    *, cut_line: LineString, start: tuple[float, float], unit: tuple[float, float],
    beams: list[tuple[dict[str, Any], tuple[float, float, float, float]]],
    walls: list[tuple[float, float, float, float]], slabs: list[tuple[float, float, float, float]],
    x: float, y: float, audit_tag: str,
) -> int:
    """Name a cut room that has no ceiling finish and measure the height left for a vehicle."""
    points = _room_points(room)
    if len(points) < 3:
        return 0
    spans = [part for part in get_parts(Polygon(points).intersection(cut_line))
             if isinstance(part, LineString) and part.length >= 1400.0]
    if not spans:
        return 0
    longest = max(spans, key=lambda span: span.length)
    left, right = sorted(_projection_distance(point, start, unit)
                         for point in (longest.coords[0], longest.coords[-1]))
    tags = (f"sheet_layout=SECTION-{section.section_id}", f"section_id={section.section_id}",
            f"floor_id={floor.floor_id}", f"room_id={room.get('id')}", audit_tag)
    level_y = y + floor.level_z_mm
    count = 0

    def text(value: str, marker: str, height: float, *extra: str) -> None:
        nonlocal count
        label = msp.add_text(value, dxfattribs={"layer": "A-ANNO", "height": 150.0})
        label.set_placement(Vec2(x + (left + right) / 2, level_y + height), align=TextEntityAlignment.CENTER)
        label.set_xdata(APPID_SCAFFOLD, xdata_strings(marker, *tags, *extra))
        count += 1

    name = str(room.get("name") or "").strip()
    if name and right - left >= max(1400.0, 190.0 * len(name)):
        text(name, "SECTION_ROOM_NAME", 650.0)
    if str(room.get("room_type") or "").casefold() != "parking":
        return count
    clearance = vehicle_clearance(
        (left, right), floor.level_z_mm, [(str(beam["beam_code"]), bounds) for beam, bounds in beams], walls, slabs)
    if clearance is None:
        return count
    count += _draw_section_dimensions(
        msp, [vehicle_dimension(floor.level_z_mm, clearance)], section, x=x, y=y, audit_tag=audit_tag,
        lanes={"vehicle_clear": x + clearance.station_mm},
        label_offset=150.0 if clearance.station_mm <= (left + right) / 2 else -720.0,
    )
    # The measured number stands at half the clear height, so the note keeps a row above it.
    text(f"CLEAR UNDER {clearance.member}", "SECTION_VEHICLE_CLEARANCE",
         max(1350.0, (clearance.underside_mm - floor.level_z_mm) / 2 + 400.0),
         f"underside_z_mm={clearance.underside_mm:g}")
    return count


def _draw_section_foundations(
    msp: Modelspace, rows: list[SectionFoundation], section: DXFSectionLineInput,
    *, x: float, y: float, audit_tag: str,
) -> int:
    """Draw Civil V2 foundations with the codes used by the plan, schedule and IFC."""
    layout = f"sheet_layout=SECTION-{section.section_id}"
    owner = f"section_id={section.section_id}"
    count = 0

    def outline(points: list[tuple[float, float]], projection: str, *tags: str) -> None:
        nonlocal count
        # C-FOOT is a HIDDEN layer: right for objects beyond the cut, wrong for cut concrete.
        attributes = {"layer": "C-FOOT", **({"linetype": "CONTINUOUS"} if projection == "cut" else {})}
        entity = msp.add_lwpolyline([(x + u, y + v) for u, v in points], close=True, dxfattribs=attributes)
        entity.set_xdata(APPID_SCAFFOLD, xdata_strings(
            *tags, layout, owner, f"projection_status={projection}", audit_tag))
        count += 1

    def note(text: str, *tags: str) -> None:
        nonlocal count
        entity = msp.add_text(text, dxfattribs={"layer": "A-ANNO", "height": 150.0})
        entity.set_xdata(APPID_SCAFFOLD, xdata_strings("SECTION_NOTE", *tags, layout, owner, audit_tag))
        count += 1

    if not rows:
        note(NO_FOUNDATION_NOTE, "projection_status=none")
        return count
    for row in rows:
        left, bottom, right, top = row.bounds
        identity = f"footing_id={row.code}"
        level = "assumed_for_coordination" if row.level_assumed else "source_value"
        outline(
            [(left, bottom), (right, bottom), (right, top), (left, top)], row.projection,
            "SECTION_FOOTING", identity, f"foundation_type={row.foundation_type}",
            f"width_mm={row.width_mm:g}", f"length_mm={row.length_mm:g}", f"depth_mm={row.depth_mm:g}",
            f"top_z_mm={top:g}", f"level_status={level}",
            f"offset_from_cut_mm={row.offset_from_cut_mm:.1f}",
            "source_table=civil_v2.foundations", "source_status=derived_preliminary",
        )
        label = msp.add_text(row.code, dxfattribs={"layer": "A-ANNO", "height": 150.0})
        station = row.label_station(
            108.0 * len(row.code), tuple(other.bounds for other in rows if other is not row))
        label.set_placement(Vec2(x + station, y + bottom + min(140.0, row.depth_mm * 0.33)),
                            align=TextEntityAlignment.CENTER)
        label.set_xdata(APPID_SCAFFOLD, xdata_strings(
            "SECTION_FOOTING_LABEL", identity, layout, owner, audit_tag))
        count += 1
        for item in row.supports:
            low, base, high, head = item.bounds
            if item.kind == "pedestal":
                outline([(low, base), (high, base), (high, head), (low, head)], item.projection,
                        "SECTION_PEDESTAL", identity, f"column_id={item.identity}",
                        "source_status=derived_preliminary")
                continue
            wide = high - low
            # The broken lower edge says that the pile continues for an unstated length.
            outline([(low, head), (low, base), (low + .35 * wide, base), (low + .45 * wide, base + 80),
                     (low + .55 * wide, base - 80), (low + .65 * wide, base), (high, base), (high, head)],
                    item.projection, "SECTION_PILE", identity, f"pile_id={item.identity}",
                    "length_status=requires_geotechnical_input", "source_status=derived_preliminary")
    if rows[0].projection == "projected":
        note("FOUNDATION IN PROJECTION", "projection_status=projected",
             *(f"footing_id={row.code}" for row in rows))
    for top in sorted({row.bounds[3] for row in rows if row.level_assumed}, reverse=True):
        note(f"Footing top {top / 1000:+.3f} m assumed / soil and engineer review required",
             f"top_z_mm={top:g}", "level_status=assumed_for_coordination")
    if any(item.kind == "pile" for row in rows for item in row.supports):
        note("Pile length not shown / soil report required", "length_status=requires_geotechnical_input")
    return count


def _section_ceiling_boards(
    finish: CeilingFinish, points: list[tuple[float, float]], spans: list[LineString],
    cut_line: LineString, start: tuple[float, float], unit: tuple[float, float],
) -> list[tuple[float, float, float, tuple[str, ...]]]:
    """Split a cut ceiling into its main board and the strips lowered under beams."""
    def stations(span: LineString) -> tuple[float, float]:
        first, last = sorted(_projection_distance(point, start, unit) for point in (span.coords[0], span.coords[-1]))
        return first, last

    if not finish.drops:
        return [(*stations(span), finish.height_mm, ()) for span in spans]
    boards: list[tuple[float, float, float, tuple[str, ...]]] = []
    for area, height, drop in finish_levels(finish, points)[0]:
        tags = () if drop is None else (f"drop_id={drop.drop_id}", f"drop_height_mm={height:g}")
        for part in get_parts(area.intersection(cut_line)):
            if (isinstance(part, LineString) and part.length > 1e-6
                    and area.contains(part.interpolate(0.5, normalized=True))):
                boards.append((*stations(part), height, tags))
    return sorted(boards)


def _section_beam_cuts(
    cut: LineString, rows: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], tuple[float, float, float, float]]]:
    projected = []
    for beam in rows:
        x0, y0, x1, y1, width, depth, top = (
            float(beam[f"{name}_m"]) * 1000
            for name in ("start_x", "start_y", "end_x", "end_y", "width", "depth", "top_z")
        )
        if not all(math.isfinite(value) for value in (x0, y0, x1, y1, width, depth, top)):
            raise ValueError(f"SECTION_BEAM_SOURCE: invalid dimensions for {beam['id']}")
        axis = LineString(((x0, y0), (x1, y1)))
        if min(axis.length, width, depth) <= 0:
            raise ValueError(f"SECTION_BEAM_SOURCE: empty solid for {beam['id']}")
        strip = axis.buffer(width / 2, cap_style="flat")
        for span in get_parts(cut.intersection(strip)):
            if span.geom_type != "LineString" or span.length <= 0.01:
                continue
            left, right = sorted(cut.project(span.boundary.geoms[index]) for index in (0, 1))
            projected.append((beam, (left, top - depth, right, top)))
    return projected


def _draw_section_beams(
    msp: Modelspace, cuts: list[tuple[dict[str, Any], tuple[float, float, float, float]]],
    section: DXFSectionLineInput, *, x: float, y: float, audit_tag: str,
) -> int:
    for beam, (left, bottom, right, top) in cuts:
        _add_rectangle(
            msp, (x + left, y + bottom, x + right, y + top), layer="A-WALL",
            xdata=xdata_strings(
                "SECTION_BEAM", f"sheet_layout=SECTION-{section.section_id}", f"section_id={section.section_id}",
                *([f"floor_id={beam['floor_id']}"] if beam.get("floor_id") else []),
                f"beam_id={beam['id']}", f"beam_code={beam['beam_code']}",
                f"top_z_mm={top:g}", f"underside_z_mm={bottom:g}", "source_status=derived_preliminary", audit_tag),
        )
    return 2 * len(cuts)


def draw_section_views(
    msp: Modelspace,
    floors: list[DXFFloorInput],
    roof: DXFRoofInput | None,
    footings: DXFFootingInput | None,
    section_lines: list[DXFSectionLineInput],
    *,
    offset_x: float,
    offset_y: float,
    audit_tag: str,
    stair_shafts: list[dict[str, Any]] | None = None,
    frame_reports: dict[str, dict[str, Any]] | None = None,
    beam_sources: list[dict[str, Any]] | None = None,
    stair_body_sources: dict[str, dict[str, Any]] | None = None,
    grid_sources: list[dict[str, Any]] | None = None,
    outside_ground_mm: float | None = None,
    parapet_solids: list[ParapetSolid] | None = None,
    guards: list[TerracePart] | None = None,
    foundation_sources: dict[str, list[dict[str, Any]]] | None = None,
    dimension_grids: list[dict[str, Any]] | None = None,
) -> list[ArchitecturalSheetView]:
    """Project persisted section cuts through the canonical wall handoff.

    The section datum is level 0.000 of the drawing. ``outside_ground_mm`` is the draft ground of the 3D model,
    drawn apart from the datum when it lies elsewhere.
    """
    outside = outside_ground_mm if outside_ground_mm is not None and abs(outside_ground_mm) >= 1 else None

    source_floors = [asdict(floor) for floor in floors]
    unframed_ids = (
        validate_stair_passage_drawing_sources(source_floors, stair_shafts or [])
        | validate_vehicle_opening_sources(source_floors)
        | validate_cased_opening_sources(source_floors)
    )
    wall_heights = elevation_wall_heights(floors)
    levels = {floor.floor_number: floor.level_z_mm for floor in floors}
    stairs = []
    for shaft in stair_shafts or []:
        source = validate_stair_surfaces(shaft, bottom_level_mm=levels[shaft["bottom_floor_number"]],
                                        top_level_mm=levels[shaft["top_floor_number"]])
        if source is not None:
            stairs.append((shaft, source))
    proposed_voids = {floor.floor_number: tuple(
        tuple((p[0], p[1]) for p in source["upper_void_vertices_mm"])
        for shaft, source in stairs if shaft["top_floor_number"] == floor.floor_number
        and "upper_slab_opening" in source) for floor in floors}
    section_slabs = {(section.section_id, str(floor.floor_id)): section_slab_projection(
        floor, (section.start_x_mm, section.start_y_mm), (section.end_x_mm, section.end_y_mm),
        proposed_voids=proposed_voids[floor.floor_number])
        for section in section_lines for floor in floors}
    section_walls = {(section.section_id, str(floor.floor_id)): section_wall_projection(
        floor, (section.start_x_mm, section.start_y_mm), (section.end_x_mm, section.end_y_mm))
        for section in section_lines for floor in floors}
    section_joinery = {}
    for section in section_lines:
        for floor in floors:
            source_walls = {str(wall["id"]): wall for wall in floor.wall_segments}
            source_openings = {str(opening["id"]): opening for opening in floor.openings}
            for opening in section_walls[(section.section_id, str(floor.floor_id))][1]:
                if opening.cut_bounds is not None:
                    section_joinery[(section.section_id, opening.opening_id)] = opening_section_detail(
                        source_openings[opening.opening_id], source_walls[opening.wall_id], floor.level_z_mm,
                        (section.start_x_mm, section.start_y_mm), (section.end_x_mm, section.end_y_mm))
    views: list[ArchitecturalSheetView] = []
    cursor_x = offset_x
    roof_levels = _roof_levels(roof)
    frozen_roofs = _frozen_roof_models(roof)
    structures = [validate_roof_structure_layout(plane) for plane, _ in frozen_roofs]
    # Civil V2 owns the foundations when the run has it. The earlier equal-pad
    # rows stay in the composition for comparison and must not be drawn as built.
    footing_rows = footings.footings if footings is not None and foundation_sources is None else []

    # Match the drawing set's canonical section_id order in both PDF and CAD.
    # New physical row IDs after a room swap must not change the numbered cuts.
    ordered_cuts = sorted(section_lines, key=lambda cut: str(cut.section_id or ""))
    for section_index, section in enumerate(ordered_cuts, start=1):
        start = (section.start_x_mm, section.start_y_mm)
        end = (section.end_x_mm, section.end_y_mm)
        length = math.dist(start, end)
        if length <= 1.0:
            continue
        unit = ((end[0] - start[0]) / length, (end[1] - start[1]) / length)
        cut_line = LineString((start, end))
        beam_cuts = _section_beam_cuts(cut_line, beam_sources or [])
        beams = [cut for cut in beam_cuts if not cut[0].get("over_walls")]
        ring_beams = [cut for cut in beam_cuts if cut[0].get("over_walls")]
        parapet_cuts = cut_parapet_section(parapet_solids or [], cut_line)
        lowest_foundation = min(
            (
                -_number(_value(footing, "depth_mm"))
                for footing in footing_rows
                if _number(_value(footing, "depth_mm")) > 0
            ),
            default=-500.0,
        )
        foundations = section_foundations(
            foundation_sources, floors, start, end, section.view_direction,
        ) if foundation_sources is not None else []
        lowest_foundation = min(lowest_foundation, min((bounds[1] for _, bounds in beams), default=0.0),
                                min((row.lowest_mm for row in foundations), default=0.0))
        max_wall_top = max(
            (
                floor.level_z_mm + wall_heights[str(wall["id"])]
                for floor in floors
                for wall in floor.wall_segments
            ),
            default=3000.0,
        )
        max_z = max(max_wall_top, roof_levels[1] if roof_levels else max_wall_top,
                    max((source["top_level_mm"] for _, source in stairs), default=0),
                    max((bounds[3] for _, bounds in beams), default=0),
                    *(patch.bounds[3] for _, patch in parapet_cuts))
        base_y = offset_y - lowest_foundation
        entity_count = 0
        statuses = [section.source_status]
        source_refs = [str(section.source_ref.get("source_id") or section.section_id)]
        cut_walls: dict[str, tuple[float, DXFFloorInput, object]] = {}
        rendered_opening_ids: set[str] = set()
        rendered_footing_ids: set[str] = set()
        projected_opening_candidates: list[SectionOpeningProfile] = []
        missing_joinery: list[str] = []
        annotation_right = cursor_x+length+700.0
        annotation_bottom = offset_y-950.0

        ground_xdata = xdata_strings(
            "SECTION_GROUND",
            f"sheet_layout=SECTION-{section.section_id}",
            f"section_id={section.section_id}",
            audit_tag,
        )
        ground = msp.add_line(
            (cursor_x, base_y),
            (cursor_x + length, base_y),
            dxfattribs={"layer": "A-ELEV"},
        )
        ground.set_xdata(APPID_SCAFFOLD, ground_xdata)
        entity_count += 1
        if outside is not None:
            earth = msp.add_line((cursor_x, base_y + outside), (cursor_x + length, base_y + outside),
                                 dxfattribs={"layer": "A-ELEV"})
            earth.set_xdata(APPID_SCAFFOLD, xdata_strings(
                "SECTION_OUTSIDE_GROUND", f"sheet_layout=SECTION-{section.section_id}", f"section_id={section.section_id}",
                f"level_z_mm={outside:g}", "source_status=preliminary", audit_tag))
            entity_count += 1
        entity_count += _draw_section_grid(
            msp, grid_sources or [], section, length, start=start, unit=unit,
            offset_x=cursor_x, ground_y=base_y, bubble_y=offset_y - 450.0, audit_tag=audit_tag,
        )

        source_refs.extend(str(beam["id"]) for beam, _ in beam_cuts)
        entity_count += _draw_section_beams(msp, beams, section, x=cursor_x, y=base_y, audit_tag=audit_tag)
        for floor in floors:
            level_y = base_y + floor.level_z_mm
            floor_xdata = xdata_strings(
                "SECTION_LEVEL",
                f"sheet_layout=SECTION-{section.section_id}",
                f"section_id={section.section_id}",
                f"floor_id={floor.floor_id}",
                f"level_z_mm={floor.level_z_mm:g}",
                audit_tag,
            )
            level = msp.add_line(
                (cursor_x, level_y),
                (cursor_x + length, level_y),
                dxfattribs={"layer": "A-ELEV"},
            )
            level.set_xdata(APPID_SCAFFOLD, floor_xdata)
            ground_suffix = (" / GL" if outside is None else " / DATUM") if floor.floor_number == min(levels) and abs(floor.level_z_mm) < 1e-6 else ""
            label = msp.add_text(
                f"FFL F{floor.floor_number} {floor.level_z_mm / 1000.0:+.2f}m{ground_suffix}",
                dxfattribs={"layer": "A-ANNO", "height": 150.0},
            )
            label.set_placement(Vec2(cursor_x - 300.0, level_y + 120.0),
                                align=TextEntityAlignment.BOTTOM_RIGHT)
            label.set_xdata(APPID_SCAFFOLD, floor_xdata)
            entity_count += 2
            slabs, slab_gaps = section_slabs[(section.section_id, str(floor.floor_id))]
            for slab_index, (left, bottom, right, top) in enumerate(slabs):
                _add_rectangle(
                    msp,
                    (
                        cursor_x + left,
                        base_y + bottom,
                        cursor_x + right,
                        base_y + top,
                    ),
                    layer="A-WALL",
                    xdata=xdata_strings(
                        "SECTION_SLAB",
                        f"sheet_layout=SECTION-{section.section_id}",
                        f"section_id={section.section_id}",
                        f"floor_id={floor.floor_id}",
                        f"span_index={slab_index}",
                        f"thickness_mm={floor.slab_thickness_mm:g}",
                        "source_status=derived_preliminary",
                        audit_tag,
                    ),
                )
                source_refs.append(str(floor.floor_id))
                entity_count += 2
            if slab_gaps:
                note = msp.add_text(f"F{floor.floor_number}: Slab source incomplete; see assumptions",
                    dxfattribs={"layer": "A-ANNO", "height": 150.0})
                note.set_placement(Vec2(cursor_x, level_y-450.0))
                note.set_xdata(APPID_SCAFFOLD, xdata_strings("SECTION_SLAB_GAP",
                    f"sheet_layout=SECTION-{section.section_id}", f"section_id={section.section_id}",
                    f"floor_id={floor.floor_id}", *(f"gap_code={gap}" for gap in slab_gaps), audit_tag))
                statuses.append("needs_data")
                entity_count += 1

            walls, openings = section_walls[(section.section_id, str(floor.floor_id))]
            wall_by_id = {str(wall["id"]): wall for wall in floor.wall_segments}
            for wall in walls:
                statuses.append(wall.source_status)
                cut_walls[wall.wall_id] = ((wall.bounds[0]+wall.bounds[2])/2, floor, wall_by_id[wall.wall_id])
                wall_xdata = xdata_strings(
                    "SECTION_WALL",
                    f"sheet_layout=SECTION-{section.section_id}",
                    f"section_id={section.section_id}",
                    f"floor_id={wall.floor_id}",
                    f"wall_id={wall.wall_id}",
                    f"source_status={wall.source_status}",
                    audit_tag,
                )
                for index, (left, bottom, right, top) in enumerate(wall.solids):
                    _add_rectangle(msp, (cursor_x+left, base_y+bottom, cursor_x+right, base_y+top),
                        layer="A-WALL", xdata=wall_xdata+[(1000, f"material_span_index={index}")])
                    entity_count += 2
                assembly = wall_by_id[wall.wall_id].get("wall_head_assembly")
                if assembly is not None:
                    for index, (left, bottom, right, top) in enumerate(section_wall_head_bounds(assembly, start, end)):
                        _add_rectangle(msp, (cursor_x+left, base_y+bottom, cursor_x+right, base_y+top),
                            layer="A-WALL", xdata=xdata_strings(
                                "SECTION_WALL_HEAD",
                                f"sheet_layout=SECTION-{section.section_id}",
                                f"section_id={section.section_id}",
                                f"floor_id={wall.floor_id}", f"wall_id={wall.wall_id}",
                                f"upper_floor_id={assembly['upper_floor_id']}",
                                f"slab_profile_sha256={assembly['slab_profile_sha256']}",
                                f"joint_span_index={index}", "supports_gravity=false",
                                "source_status=derived_preliminary", audit_tag,
                            ))
                        entity_count += 1

            for room in floor.rooms:
                finish = read_ceiling_finish(room, floor.floor_id)
                if finish is None and dimension_grids:
                    entity_count += _draw_section_open_room(
                        msp, room, floor, section, cut_line=cut_line, start=start, unit=unit, beams=beams,
                        walls=[solid for wall in walls for solid in wall.solids],
                        slabs=[bounds for upper in floors if upper.level_z_mm > floor.level_z_mm
                               for bounds in section_slabs[(section.section_id, str(upper.floor_id))][0]],
                        x=cursor_x, y=base_y, audit_tag=audit_tag,
                    )
                if finish is None or not room.get("boundary_vertices"):
                    continue
                surface = finish_surface(finish, _room_points(room))
                spans = [part for part in get_parts(surface.intersection(cut_line))
                         if isinstance(part, LineString) and part.length > 1e-6
                         and surface.contains(part.interpolate(0.5, normalized=True))]
                ceiling_y = level_y + finish.height_mm
                section_tags = (f"sheet_layout=SECTION-{section.section_id}",
                                f"section_id={section.section_id}", f"floor_id={floor.floor_id}",
                                *finish.source_tags, audit_tag)
                for left, right, height, drop_tags in _section_ceiling_boards(
                    finish, _room_points(room), spans, cut_line, start, unit,
                ):
                    board_y = level_y + height
                    edges = [((cursor_x+left, board_y), (cursor_x+right, board_y))]
                    if drop_tags:
                        # A lowered strip closes against the main ceiling at each cut end.
                        edges.extend(((cursor_x+end, board_y), (cursor_x+end, ceiling_y)) for end in (left, right))
                    for first, second in edges:
                        line = msp.add_line(first, second, dxfattribs={"layer": "A-CEIL"})
                        line.set_xdata(APPID_SCAFFOLD, xdata_strings(
                            "SECTION_CEILING_FINISH", *section_tags, *drop_tags))
                        entity_count += 1
                if spans:
                    room_name = str(room.get("name") or "").strip()
                    longest = max(spans, key=lambda span: span.length)
                    if room_name and longest.length >= max(1400., 190.*len(room_name)):
                        middle = longest.interpolate(0.5, normalized=True)
                        station = _projection_distance((middle.x, middle.y), start, unit)
                        label = msp.add_text(room_name, dxfattribs={"layer": "A-ANNO", "height": 150.})
                        label.set_placement(Vec2(cursor_x+station, level_y+650.), align=TextEntityAlignment.CENTER)
                        label.set_xdata(APPID_SCAFFOLD, xdata_strings("SECTION_ROOM_NAME", *section_tags))
                        entity_count += 1
                    if dimension_grids and longest.length >= 1400.:
                        middle = longest.interpolate(0.5, normalized=True)
                        station = _projection_distance((middle.x, middle.y), start, unit)
                        label = msp.add_text(f"CH {finish.height_mm / 1000:.2f}",
                                             dxfattribs={"layer": "A-ANNO", "height": 150.})
                        label.set_placement(Vec2(cursor_x+station, level_y+1350.), align=TextEntityAlignment.CENTER)
                        label.set_xdata(APPID_SCAFFOLD, xdata_strings("SECTION_CEILING_HEIGHT", *section_tags))
                        entity_count += 1

            for opening in openings:
                if opening.cut_bounds is None:
                    if opening.projected_bounds is not None:
                        projected_opening_candidates.append(opening)
                    continue
                statuses.append(opening.source_status)
                left, bottom, right, top = opening.cut_bounds
                _add_rectangle(
                    msp,
                    (cursor_x+left, base_y+bottom, cursor_x+right, base_y+top),
                    layer="A-DOOR" if "door" in opening.opening_type.casefold() else "A-WIND",
                    xdata=xdata_strings(
                        "SECTION_OPENING",
                        f"sheet_layout=SECTION-{section.section_id}",
                        f"section_id={section.section_id}",
                        f"floor_id={opening.floor_id}",
                        f"opening_id={opening.opening_id}",
                        f"wall_id={opening.wall_id}",
                        "projection_status=cut",
                        f"source_status={opening.source_status}",
                        audit_tag,
                    ),
                )
                rendered_opening_ids.add(opening.opening_id)
                entity_count += 1
                detail = section_joinery[(section.section_id, opening.opening_id)]
                if detail is None:
                    if opening.opening_id not in unframed_ids:
                        missing_joinery.append(opening.opening_id)
                        statuses.append("needs_data")
                    continue
                statuses.append(detail.depth_profile["source_status"])
                for piece_index, (component, (left, bottom, right, top)) in enumerate(detail.contours):
                    _add_rectangle(msp, (cursor_x+left, base_y+bottom, cursor_x+right, base_y+top),
                        layer="A-DOOR" if opening.opening_type == "door" else "A-WIND",
                        xdata=xdata_strings("SECTION_JOINERY_COMPONENT",
                            f"sheet_layout=SECTION-{section.section_id}", f"section_id={section.section_id}",
                            f"floor_id={opening.floor_id}", f"wall_id={opening.wall_id}",
                            f"opening_id={opening.opening_id}", f"component={component}",
                            f"piece_index={piece_index}", f"recipe_version={SECTION_RECIPE_VERSION}",
                            f"face_profile_checksum={detail.face_profile['checksum']}",
                            f"depth_profile_checksum={detail.depth_profile['checksum']}",
                            f"source_status={detail.depth_profile['source_status']}", audit_tag))
                    entity_count += 1

        # A ring beam lies in the wall that goes on to the roof, so its cut is drawn over the wall.
        entity_count += _draw_section_beams(msp, ring_beams, section, x=cursor_x, y=base_y, audit_tag=audit_tag)
        for shaft, source in stairs:
            stair_edges = section_stair_edges(source, start, end)
            shaft_id = str(shaft["id"])
            scene_stair = (stair_body_sources or {}).get(shaft_id)
            body_cuts = section_stair_body_cuts(scene_stair, start, end) if scene_stair is not None else []
            if not stair_edges and not body_cuts:
                continue
            source_refs.append(shaft_id)
            statuses.append("needs_data")
            common = [f"sheet_layout=SECTION-{section.section_id}", f"section_id={section.section_id}",
                      f"stair_id={shaft['id']}", f"geometry_sha256={source['geometry_sha256']}",
                      "source_status=derived_preliminary", audit_tag]
            for element_id, part, area in body_cuts:
                tags = xdata_strings("SECTION_STAIR_BODY", *common, f"element_id={element_id}", f"body_part={part}")
                rings = [[(cursor_x + 1000 * x, base_y + 1000 * z) for x, z in list(ring.coords)[:-1]]
                         for ring in (area.exterior, *area.interiors)]
                fill = msp.add_hatch(color=9 if part == "tread_cap" else 8, dxfattribs={"layer": "A-STAIR"})
                fill.set_xdata(APPID_SCAFFOLD, tags)
                for index, ring in enumerate(rings):
                    fill.paths.add_polyline_path(ring, is_closed=True, flags=1 if index == 0 else 0)
                    outline = msp.add_lwpolyline(ring, close=True, dxfattribs={"layer": "A-STAIR"})
                    outline.set_xdata(APPID_SCAFFOLD, tags)
                    entity_count += 1
                entity_count += 1
            for a, b, ids in stair_edges:
                entity = msp.add_line((cursor_x+a[0], base_y+a[1]), (cursor_x+b[0], base_y+b[1]),
                                      dxfattribs={"layer": "A-STAIR"})
                entity.set_xdata(APPID_SCAFFOLD, xdata_strings("SECTION_STAIR_SURFACE", *common,
                    *(f"surface_id={identity}" for identity in ids)))
                entity_count += 1
            if dimension_grids:
                for station, landing_z, text in landing_level_marks(source, start, end):
                    entity_count += _draw_section_mark(
                        msp, text, "SECTION_STAIR_LEVEL", section, (cursor_x + station, base_y + landing_z + 170.0),
                        f"stair_id={shaft_id}", f"level_z_mm={landing_z:g}", audit_tag)
            captions = ["Stair surfaces / proposed slab opening" if "upper_slab_opening" in source
                        else "Stair surfaces / slab opening not supplied",
                        "Verify headroom, guard, structure and BOQ"]
            for caption in captions:
                note = msp.add_text(caption, dxfattribs={"layer": "A-ANNO", "height": 150.0})
                note.set_placement(Vec2(cursor_x, annotation_bottom))
                note.set_xdata(APPID_SCAFFOLD, xdata_strings("SECTION_STAIR_COORDINATION_GAP", *common,
                    "gap_code=ARCH_STAIR_DETAIL_SOURCE_GAP"))
                annotation_right = max(annotation_right, bbox.extents([note]).extmax.x+200)
                annotation_bottom -= 220
                entity_count += 1

        if missing_joinery:
            note = msp.add_text("Opening section assembly missing",
                dxfattribs={"layer": "A-ANNO", "height": 150.0})
            note.set_placement(Vec2(cursor_x, offset_y-650))
            note.set_xdata(APPID_SCAFFOLD, xdata_strings("SECTION_OPENING_ASSEMBLY_GAP",
                f"sheet_layout=SECTION-{section.section_id}", f"section_id={section.section_id}",
                *(f"opening_id={identity}" for identity in missing_joinery),
                f"gap_code={SECTION_ASSEMBLY_GAP}", audit_tag))
            annotation_right = max(annotation_right, bbox.extents([note]).extmax.x+200.0)
            entity_count += 1

        # A section may legitimately miss every opening. Show the nearest
        # persisted opening in projection and label that fact instead of
        # inventing an opening on the cut plane.
        if not rendered_opening_ids and projected_opening_candidates:
            opening = min(projected_opening_candidates, key=lambda row: (row.offset_from_cut_mm, row.opening_id))
            assert opening.projected_bounds is not None
            left, bottom, right, top = opening.projected_bounds
            statuses.append(opening.source_status)
            _add_rectangle(
                msp,
                (cursor_x+left, base_y+bottom, cursor_x+right, base_y+top),
                layer="A-DOOR" if "door" in opening.opening_type.casefold() else "A-WIND",
                xdata=xdata_strings(
                    "SECTION_OPENING",
                    f"sheet_layout=SECTION-{section.section_id}",
                    f"section_id={section.section_id}",
                    f"floor_id={opening.floor_id}",
                    f"opening_id={opening.opening_id}",
                    f"wall_id={opening.wall_id}",
                    "projection_status=projected",
                    f"offset_from_cut_mm={opening.offset_from_cut_mm:.1f}",
                    f"source_status={opening.source_status}",
                    audit_tag,
                ),
            )
            projection_note = msp.add_text(
                "OPENING IN PROJECTION",
                dxfattribs={"layer": "A-ANNO", "height": 200.0},
            )
            projection_note.set_placement(
                Vec2(
                    cursor_x,
                    offset_y - 450.0,
                )
            )
            projection_note.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings(
                    "SECTION_NOTE",
                    f"sheet_layout=SECTION-{section.section_id}",
                    f"opening_id={opening.opening_id}",
                    "projection_status=projected",
                    audit_tag,
                ),
            )
            rendered_opening_ids.add(opening.opening_id)
            entity_count += 2

        projected_footings: list[tuple[tuple[float, float, float, str], Any, float, float]] = []
        cut_path = LineString((start, end))

        def draw_footing(footing: Any, left: float, right: float, level: float, *,
                         projection: str, offset_from_cut: float) -> None:
            depth = _number(_value(footing, "depth_mm"))
            footing_id = str(_value(footing, "id", ""))
            _add_rectangle(
                msp, (cursor_x+left, base_y+level-depth, cursor_x+right, base_y+level),
                layer="C-FOOT",
                xdata=xdata_strings(
                    "SECTION_FOOTING", f"sheet_layout=SECTION-{section.section_id}",
                    f"footing_id={footing_id}", f"wall_id={_value(footing, 'wall_segment_id', '')}",
                    f"projection_status={projection}", f"offset_from_cut_mm={offset_from_cut:.1f}",
                    f"source_status={_value(footing, 'source_status', 'needs_data')}", audit_tag,
                ),
            )
            rendered_footing_ids.add(footing_id)

        lowest_level = min((floor.level_z_mm for floor in floors), default=0.0)
        for footing in footing_rows:
            footing_id = str(_value(footing, "id", ""))
            wall_id = str(_value(footing, "wall_segment_id", ""))
            cut = cut_walls.get(wall_id)
            width = _number(_value(footing, "width_mm"))
            length_mm = _number(_value(footing, "length_mm"), width)
            x_raw, y_raw = _value(footing, "x_mm"), _value(footing, "y_mm")
            if x_raw is not None and y_raw is not None and width > 0. and length_mm > 0.:
                x, y = _number(x_raw), _number(y_raw)
                footprint = box(x, y, x+width, y+length_mm)
                intersection = cut_path.intersection(footprint)
                if intersection.geom_type == "LineString" and intersection.length > 1e-6:
                    stations = [_projection_distance(point, start, unit) for point in intersection.coords]
                    draw_footing(footing, min(stations), max(stations), cut[1].level_z_mm if cut else lowest_level,
                                 projection="cut", offset_from_cut=0.)
                    entity_count += 1
                else:
                    stations = [_projection_distance(point, start, unit) for point in footprint.exterior.coords]
                    projected_footings.append(((cut_path.distance(footprint), x, y, footing_id),
                                              footing, min(stations), max(stations)))
            elif x_raw is None and y_raw is None and cut is not None and width > 0.:
                distance, floor, _wall = cut
                draw_footing(footing, distance-width/2, distance+width/2, floor.level_z_mm,
                             projection="cut", offset_from_cut=0.)
                entity_count += 1

        if not rendered_footing_ids and projected_footings:
            (offset_from_cut, _, _, footing_id), footing, left, right = min(projected_footings, key=lambda row: row[0])
            draw_footing(footing, left, right, lowest_level, projection="projected", offset_from_cut=offset_from_cut)
            projection_note = msp.add_text("FOUNDATION IN PROJECTION",
                dxfattribs={"layer": "A-ANNO", "height": 200.0})
            projection_note.set_xdata(APPID_SCAFFOLD, xdata_strings(
                "SECTION_NOTE", f"sheet_layout=SECTION-{section.section_id}",
                f"footing_id={footing_id}", "projection_status=projected", audit_tag,
            ))
            entity_count += 2

        if foundation_sources is not None:
            entity_count += _draw_section_foundations(
                msp, foundations, section, x=cursor_x, y=base_y, audit_tag=audit_tag,
            )
        source_refs.extend(row.code for row in foundations)

        roof_cut_levels: list[tuple[float, float, str]] = []
        if frozen_roofs:
            has_member_cut = False
            for (plane, solved), structure in zip(frozen_roofs, structures, strict=True):
                cuts = [span for face in solved["faces"] for span in _roof_face_cuts(face,start,unit,length)]
                entity_count += _draw_frozen_roof_edges(
                    msp, plane, solved, cuts, offset_x=cursor_x, offset_y=base_y,
                    marker="SECTION_ROOF_PROFILE", layout_name=f"SECTION-{section.section_id}",
                    audit_tag=audit_tag, extra="projection_status=cut",
                )
                if dimension_grids:
                    entity_count += _draw_section_roof_closure(
                        msp, plane, solved, cuts, section, x=cursor_x, y=base_y, audit_tag=audit_tag)
                if cuts:
                    roof_cut_levels.extend((z, station, str(plane["id"])) for edge in cuts for station, z in edge)
                    entity_count += _draw_roof_source_gaps(
                        msp, plane, solved, layout_name=f"SECTION-{section.section_id}",
                        marker="SECTION_ROOF_SOURCE_GAP", offset_x=cursor_x, offset_y=base_y,
                        structure=structure,
                        audit_tag=audit_tag, frame_report=(frame_reports or {}).get(str(plane["id"])),
                    )
                    source_refs.append(str(plane.get("id", plane.get("label", "roof"))))
                    statuses.append("derived_preliminary")
                if structure is not None:
                    for index, member in enumerate(structure.members):
                        axis = cut_roof_member_axis(member, start, end)
                        if axis is not None:
                            _draw_projected_roof_member_axis(
                                msp, structure, index, axis, offset_x=cursor_x, offset_y=base_y,
                                marker=SECTION_AXIS_MARKER, layout_name=f"SECTION-{section.section_id}",
                                audit_tag=audit_tag,
                            )
                            has_member_cut = True
                            entity_count += 1
            if has_member_cut:
                _draw_roof_member_legend(msp, f"SECTION-{section.section_id}", audit_tag, section=True)
                entity_count += 1
        elif roof_levels:
            eave, ridge = roof_levels
            roof_xdata = xdata_strings(
                "SECTION_ROOF_PROFILE",
                f"sheet_layout=SECTION-{section.section_id}",
                f"eave_elevation_mm={eave:g}",
                f"ridge_elevation_mm={ridge:g}",
                "source_status=derived_preliminary",
                audit_tag,
            )
            points = [
                (cursor_x, base_y + eave),
                (cursor_x + length / 2.0, base_y + ridge),
                (cursor_x + length, base_y + eave),
            ]
            roof_line = msp.add_lwpolyline(points, dxfattribs={"layer": "A-ROOF"})
            roof_line.set_xdata(APPID_SCAFFOLD, roof_xdata)
            entity_count += 1

        entity_count += _draw_parapet_regions(
            msp, parapet_cuts, x=cursor_x, y=base_y,
            layout=f"SECTION-{section.section_id}", audit_tag=audit_tag,
        )
        entity_count += _draw_terrace_parts(
            msp, terrace_section(guards or [], cut_line), x=cursor_x, y=base_y,
            layout=f"SECTION-{section.section_id}", audit_tag=audit_tag, source_refs=source_refs,
        )
        if roof_cut_levels:
            z, station, roof_id = max(roof_cut_levels)
            datum_y = base_y + z
            tags = xdata_strings(
                "SECTION_ROOF_CUT_LEVEL", f"sheet_layout=SECTION-{section.section_id}",
                f"section_id={section.section_id}", f"roof_plane_id={roof_id}", f"level_z_mm={z:g}",
                f"station_mm={station:g}", audit_tag,
            )
            datum = msp.add_line((cursor_x - 130.0, datum_y), (cursor_x, datum_y), dxfattribs={"layer": "A-ANNO"})
            marker = msp.add_text(f"ROOF CUT {z / 1000:+.2f}m", dxfattribs={"layer": "A-ANNO", "height": 150.0})
            marker.set_placement(Vec2(cursor_x - 300.0, datum_y + 120.0), align=TextEntityAlignment.BOTTOM_RIGHT)
            datum.set_xdata(APPID_SCAFFOLD, tags)
            marker.set_xdata(APPID_SCAFFOLD, tags)
            entity_count += 2

        if dimension_grids:
            top_floor = max(floors, key=lambda floor: floor.floor_number)
            wall_head = max((solid[3] for wall in section_walls[(section.section_id, str(top_floor.floor_id))][0]
                             for solid in wall.solids), default=None)
            marks, wall_head_shown = section_levels(
                (floor.level_z_mm for floor in floors), wall_head,
                max(roof_cut_levels)[0] if roof_cut_levels else None,
            )
            bubble_y = offset_y - 450.0
            entity_count += _draw_section_dimensions(
                msp, [*grid_dimensions(grid_stations(dimension_grids, start, unit, length)), *level_dimensions(marks)],
                section, x=cursor_x, y=base_y, audit_tag=audit_tag,
                lanes={"grid_bay": bubble_y - 700.0, "grid_total": bubble_y - 1400.0,
                       "level_step": cursor_x + length + 550.0},
            )
            if wall_head is not None and wall_head_shown:
                entity_count += _draw_section_level_label(
                    msp, f"WALL HEAD {wall_head / 1000:+.2f}m", "SECTION_WALL_HEAD_LEVEL", section,
                    x=cursor_x, y=base_y + wall_head + 120.0, level_mm=wall_head, audit_tag=audit_tag)
            ground_level = min(floor.level_z_mm for floor in floors)
            if abs(ground_level) >= 1e-6:
                # The lowest floor is not at the ground line, so the ground needs its own label.
                above = ground_level >= LEVEL_LABEL_GAP_MM or ground_level < 0
                entity_count += _draw_section_level_label(
                    msp, "GL +0.00m" if outside is None else "DATUM +0.00m", "SECTION_GROUND_LEVEL", section, x=cursor_x,
                    y=base_y + (120.0 if above else -420.0), level_mm=0.0, audit_tag=audit_tag)
            if outside is not None:
                # The label hangs below its own line. It steps down again where the datum label already does.
                shared = 0 < ground_level < LEVEL_LABEL_GAP_MM
                drop = min(-420.0, -750.0 - outside) if shared and outside < 0 else -420.0
                entity_count += _draw_section_level_label(
                    msp, f"OUTSIDE GROUND {_level_text(outside)}m (DRAFT)", "SECTION_OUTSIDE_GROUND_LEVEL", section,
                    x=cursor_x, y=base_y + outside + drop, level_mm=outside, audit_tag=audit_tag)

        title = msp.add_text(
            f"SECTION {section.section_id} / {section.view_direction.replace('_', ' ')}",
            dxfattribs={"layer": "A-ANNO", "height": 220.0},
        )
        title.set_placement(
            Vec2(cursor_x + length / 2.0, base_y + max_z + 600.0),
            align=TextEntityAlignment.CENTER,
        )
        title.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "SECTION_TITLE",
                f"sheet_layout=SECTION-{section.section_id}",
                f"section_id={section.section_id}",
                audit_tag,
            ),
        )
        entity_count += 1
        section_entities = [entity for entity in msp
            if entity.has_xdata(APPID_SCAFFOLD)
            and f"sheet_layout=SECTION-{section.section_id}" in {
                str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD) if tag.code == 1000
            }]
        # Preserve editable raw section source at its original 150mm minimum;
        # the composed sheet refits the rail to its REAL viewport/paper scale.
        fit_section_gap_notes(section_entities, 50.0, minimum_model_height_mm=150.)
        actual_bounds = bbox.extents(section_entities, fast=False)
        views.append(
            ArchitecturalSheetView(
                layout_name=f"SECTION-{section.section_id}",
                drawing_title=f"BUILDING SECTION {section.section_id}",
                sheet_number=f"A3-{section_index:02d}",
                bounds=(
                    min(cursor_x - 2500.0, actual_bounds.extmin.x),
                    min(annotation_bottom, actual_bounds.extmin.y),
                    max(annotation_right, actual_bounds.extmax.x),
                    max(base_y + max_z + 1100.0, actual_bounds.extmax.y),
                ),
                entity_count=entity_count,
                source_status=_status(statuses),
                source_refs=tuple(source_refs),
                model_kind="building_section",
            )
        )
        cursor_x += length + 5000.0

    return views


def _building_bounds(
    floors: list[DXFFloorInput],
) -> tuple[float, float, float, float] | None:
    footprint_points = [point for floor in floors for point in floor.footprint]
    wall_points = [
        point
        for floor in floors
        for wall in floor.wall_segments
        for point in _wall_points(wall)
    ]
    points = [*footprint_points, *wall_points]
    if not points:
        points = [
            point
            for floor in floors
            for room in floor.rooms
            for point in _room_points(room)
        ]
    if not points:
        return None
    return (
        min(point[0] for point in points),
        min(point[1] for point in points),
        max(point[0] for point in points),
        max(point[1] for point in points),
    )


def _round_infill(
    msp: Modelspace, bounds: tuple[float, float, float, float], host: BaseGeometry,
    *, frame_mm: float, tags: tuple[str, ...],
) -> int:
    """As on A2, retain the rough opening and plot the circular insert at real size."""
    left, bottom, right, top = bounds
    cx, cy = (left + right) / 2, (bottom + top) / 2
    outer = min(right - left, top - bottom) / 2
    count = 0
    for side, radius in (("outer", outer), ("inner", outer - frame_mm)):
        if radius <= 0 or (side == "inner" and frame_mm <= 0):
            continue
        attrs = {"layer": "A-WIND", "color": 7, "lineweight": 35 if side == "outer" else 18}
        data = xdata_strings("ELEVATION_CIRCULAR_INFILL", f"edge={side}", *tags)
        for start, end in visible_arcs(cx, cy, radius, host):
            if (start, end) == (0., 360.):
                edge = msp.add_circle((cx, cy), radius, dxfattribs=attrs)
            else:
                edge = msp.add_arc((cx, cy), radius, start, end, dxfattribs=attrs)
            edge.set_xdata(APPID_SCAFFOLD, data)
            count += 1
    return count


def _add_elevation_region(
    msp: Modelspace, region: BaseGeometry, *, layer: str, xdata: Any, construction: bool = False,
) -> int:
    count = 0
    for ring, hole in elevation_region_rings(region):
        entity = msp.add_lwpolyline(ring, close=True, dxfattribs={"layer": layer})
        if construction:
            entity.dxf.true_color = 0x888888
            entity.dxf.lineweight = 9
            if "DASHED" not in msp.doc.linetypes:
                msp.doc.linetypes.add("DASHED", pattern=[12., 8., -4.], description="Construction line")
            entity.dxf.linetype = "DASHED"
            entity.dxf.ltscale = 6.
        entity.set_xdata(APPID_SCAFFOLD, [*xdata, (1000, f"visibility_ring={'hole' if hole else 'outer'}")])
        count += 1
    return count


def draw_elevation_views(
    msp: Modelspace,
    floors: list[DXFFloorInput],
    roof: DXFRoofInput | None,
    *,
    offset_x: float,
    offset_y: float,
    audit_tag: str,
    front_orientation: str | None = None,
    site_boundary: DXFSiteBoundaryInput | None = None,
    stair_shafts: list[dict[str, Any]] | None = None,
    frame_reports: dict[str, dict[str, Any]] | None = None,
    parapet_solids: list[ParapetSolid] | None = None,
    guards: list[TerracePart] | None = None,
    entry_scene: dict[str, Any] | None = None,
) -> list[ArchitecturalSheetView]:
    """Create four source-driven facade projections from exterior walls."""

    source_floors = [asdict(floor) for floor in floors]
    unframed_ids = (
        validate_stair_passage_drawing_sources(source_floors, stair_shafts or [])
        | validate_vehicle_opening_sources(source_floors)
        | validate_cased_opening_sources(source_floors)
    )
    bounds = _building_bounds(floors)
    if bounds is None:
        return []
    roof_levels = _roof_levels(roof)
    frozen_roofs = _frozen_roof_models(roof)
    structures = [validate_roof_structure_layout(plane) for plane, _ in frozen_roofs]
    wall_heights = elevation_wall_heights(floors)
    facades = elevation_facades(floors)
    storeys = {facade.direction: elevation_storey_projection(facade, wall_heights)
               for facade in facades}
    wall_heads = {str(wall["id"]): wall["wall_head_assembly"] for floor in floors
                  for wall in floor.wall_segments if "wall_head_assembly" in wall}
    max_wall_top = max(
        (
            floor.level_z_mm + wall_heights[str(wall["id"])]
            for floor in floors
            for wall in floor.wall_segments
        ),
        default=0.0,
    )
    max_z = max(max_wall_top, roof_levels[1] if roof_levels else max_wall_top,
                *(solid.top_mm for solid in parapet_solids or []))
    bearings = ("north", "northeast", "east", "southeast", "south",
                "southwest", "west", "northwest")
    if front_orientation is not None and front_orientation not in bearings:
        raise ValueError("Elevation frontage must be a normalized compass bearing")
    opening_spans = elevation_opening_spans(floors)
    # Source projection axes/layout IDs stay fixed; source frontage determines
    # their human role/bearing, not a relabelled or rotated source wall.
    frame = resolve_drawing_orientation(front_orientation, site_boundary) if front_orientation is not None else None
    views: list[ArchitecturalSheetView] = []
    cursor_x = offset_x

    for elevation_index, facade in enumerate(facades, start=1):
        direction = facade.direction
        view_axis = "x" if facade.axis == 0 else "y"
        title_text = facade.title(front_orientation, orientation_frame=frame)
        selected = facade.walls
        width = facade.width_mm
        statuses: list[str] = []
        source_refs: list[str] = []
        entity_count = 0
        selected_ids = {str(_value(wall, "id", "")) for _floor, wall in selected}

        def project(coordinate: float) -> float:
            point = (coordinate, 0.0) if facade.axis == 0 else (0.0, coordinate)
            return cursor_x + facade.project(point)

        ground = msp.add_line(
            (cursor_x, offset_y),
            (cursor_x + width, offset_y),
            dxfattribs={"layer": "A-ELEV"},
        )
        ground.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "ELEVATION_GROUND",
                f"sheet_layout=ELEV-{direction}",
                f"direction={direction}",
                audit_tag,
            ),
        )
        entity_count += 1

        for selected_floor, selected_wall in selected:
            wall_start, wall_end = _wall_points(selected_wall)
            first = wall_start[0] if view_axis == "x" else wall_start[1]
            second = wall_end[0] if view_axis == "x" else wall_end[1]
            wall_min = min(project(first), project(second))
            wall_max = max(project(first), project(second))
            if math.isclose(wall_min, wall_max, abs_tol=1.0):
                continue
            wall_id = str(_value(selected_wall, "id", ""))
            wall_status = str(
                _value(
                    selected_wall,
                    "source_status",
                    _value(selected_wall, "status", "needs_data"),
                )
            )
            statuses.append(wall_status)
            source_refs.append(wall_id)
            entity_count += _add_elevation_region(
                msp,
                translate(facade.wall_regions[wall_id], cursor_x, offset_y),
                layer="A-WALL",
                xdata=xdata_strings(
                    "ELEVATION_WALL",
                    f"sheet_layout=ELEV-{direction}",
                    f"direction={direction}",
                    f"wall_id={wall_id}",
                    f"floor_id={selected_floor.floor_id}",
                    f"source_status={wall_status}",
                    audit_tag,
                ),
            )

        for wall_id, region in facade.wall_head_regions.items():
            head = wall_heads[wall_id]
            statuses.append("derived_preliminary")
            source_refs.append(wall_id)
            entity_count += _add_elevation_region(
                msp, translate(region, cursor_x, offset_y), layer="A-ELEV",
                xdata=xdata_strings(
                    "ELEVATION_WALL_HEAD", f"sheet_layout=ELEV-{direction}", f"direction={direction}",
                    f"wall_id={wall_id}", f"floor_id={head['floor_id']}",
                    f"upper_floor_id={head['upper_floor_id']}",
                    f"slab_profile_sha256={head['slab_profile_sha256']}",
                    "supports_gravity=false", "source_status=derived_preliminary", audit_tag,
                ),
            )

        slabs, storey_gaps = storeys[direction]
        for slab in slabs:
            left, bottom, right, top = slab.bounds
            _add_rectangle(msp, (cursor_x+left, offset_y+bottom, cursor_x+right, offset_y+top),
                layer="A-ELEV", xdata=xdata_strings("ELEVATION_SLAB",
                    f"sheet_layout=ELEV-{direction}", f"direction={direction}",
                    f"floor_id={slab.floor_id}", f"floor_number={slab.floor_number}",
                    *([f"span_index={slab.span_index}"] if slab.span_index is not None else []),
                    "source_ref=bim.floors", "source_status=derived_preliminary", audit_tag))
            source_refs.append(slab.floor_id)
            entity_count += 1
        if storey_gaps:
            statuses.append("needs_data")
            note = msp.add_text("Slab/storey source incomplete; see assumptions",
                dxfattribs={"layer": "A-ANNO", "height": 150.0})
            note.set_placement(Vec2(cursor_x, offset_y-600))
            note.set_xdata(APPID_SCAFFOLD, xdata_strings("ELEVATION_STOREY_GAP",
                f"sheet_layout=ELEV-{direction}", f"direction={direction}",
                *(f"gap_code={gap}" for gap in storey_gaps), audit_tag))
            entity_count += 1

        wall_by_id = {
            str(_value(selected_wall, "id", "")): (selected_floor, selected_wall)
            for selected_floor, selected_wall in selected
        }
        missing_assemblies: list[str] = []
        for floor in floors:
            for opening in floor.openings:
                wall_id = str(_value(opening, "host_wall_segment_id", ""))
                source = wall_by_id.get(wall_id)
                if source is None or wall_id not in selected_ids:
                    continue
                opening_id = str(_value(opening, "id", ""))
                opening_first, opening_second, bottom, top = opening_spans[opening_id]
                coordinate_index = 0 if view_axis == "x" else 1
                aperture_left, aperture_right = sorted(
                    (project(opening_first[coordinate_index]), project(opening_second[coordinate_index]))
                )
                opening_type = str(_value(opening, "opening_type", "opening"))
                opening_status = str(
                    _value(
                        opening,
                        "source_status",
                        _value(opening, "status", "needs_data"),
                    )
                )
                visible_host = translate(facade.wall_regions[wall_id], cursor_x, offset_y)
                aperture = box(aperture_left, offset_y+bottom, aperture_right, offset_y+top).intersection(visible_host)
                if aperture.is_empty or aperture.area <= 1e-6:
                    continue
                statuses.append(opening_status)
                source_refs.append(opening_id)
                circular = opening.get("opening_subtype") == "fixed_circular_infill"
                entity_count += _add_elevation_region(
                    msp,
                    aperture, construction=circular,
                    layer="A-DOOR" if "door" in opening_type.casefold() else "A-WIND",
                    xdata=xdata_strings(
                        "ELEVATION_OPENING",
                        f"sheet_layout=ELEV-{direction}",
                        f"direction={direction}",
                        f"opening_id={_value(opening, 'id', '')}",
                        f"wall_id={wall_id}",
                        f"floor_id={floor.floor_id}",
                        f"source_status={opening_status}",
                        audit_tag,
                    ),
                )
                bounds = (aperture_left, offset_y + bottom, aperture_right, offset_y + top)
                detail = opening_facade_detail(opening, bounds)
                if circular:
                    entity_count += _round_infill(
                        msp, bounds, visible_host, frame_mm=float(detail.profile["frame_face_mm"]) if detail else 0.,
                        tags=(f"sheet_layout=ELEV-{direction}", f"direction={direction}",
                              f"opening_id={opening_id}", f"wall_id={wall_id}", f"floor_id={floor.floor_id}",
                              f"source_status={opening_status}", "opening_subtype=fixed_circular_infill", audit_tag),
                    )
                if detail is None:
                    if opening_id not in unframed_ids:
                        statuses.append("needs_data")
                        missing_assemblies.append(opening_id)
                    continue
                statuses.append(str(detail.profile["source_status"]))
                shared_tags = (
                    f"sheet_layout=ELEV-{direction}", f"direction={direction}",
                    f"opening_id={opening_id}", f"wall_id={wall_id}", f"floor_id={floor.floor_id}",
                    f"profile_id={detail.profile['profile_id']}",
                    f"profile_checksum={detail.profile['checksum']}",
                    f"recipe={OPENING_RECIPE_VERSION}",
                    f"source_status={detail.profile['source_status']}", audit_tag,
                )
                for marker, contour in detail.contours:
                    entity_count += _add_elevation_region(msp, box(*contour).intersection(visible_host),
                        layer="A-OPEN-FRAME", xdata=xdata_strings(marker, *shared_tags))
                gray = round(GLAZING_GRAY * 255)
                for first_point, second_point in detail.glazing:
                    clipped = LineString([first_point, second_point]).intersection(visible_host)
                    pieces = list(clipped.geoms) if hasattr(clipped, "geoms") else [clipped]
                    for piece in pieces:
                        if piece.geom_type != "LineString" or piece.length <= 1e-6:
                            continue
                        coordinates = list(piece.coords)
                        line = msp.add_line(coordinates[0], coordinates[-1],
                            dxfattribs={"layer": "A-OPEN-GLAZ", "true_color": (gray << 16) | (gray << 8) | gray})
                        line.set_xdata(APPID_SCAFFOLD, xdata_strings("ELEVATION_GLAZING", *shared_tags))
                        entity_count += 1
                gray = round(RECESS_GRAY * 255)
                for left, lower, right, upper in detail.tone_bands:
                    clipped = box(left, lower, right, upper).intersection(visible_host)
                    rings = list(elevation_region_rings(clipped))
                    if not rings:
                        continue
                    hatch = msp.add_hatch(dxfattribs={"layer": "A-OPEN-TONE",
                        "true_color": (gray << 16) | (gray << 8) | gray})
                    hatch.set_solid_fill()
                    for ring, hole in rings:
                        hatch.paths.add_polyline_path(ring, is_closed=True, flags=0 if hole else 1)
                    hatch.set_xdata(APPID_SCAFFOLD, xdata_strings("ELEVATION_RECESS_TONE", *shared_tags))
                    entity_count += 1

        if missing_assemblies:
            note = msp.add_text("Opening assembly missing; verify frame/leaf source",
                               dxfattribs={"layer": "A-ANNO", "height": 150.0})
            note.set_placement(Vec2(cursor_x, offset_y - 400.0))
            note.set_xdata(APPID_SCAFFOLD, xdata_strings("ELEVATION_DETAIL_GAP",
                f"sheet_layout=ELEV-{direction}", f"direction={direction}",
                *(f"opening_id={identity}" for identity in missing_assemblies), audit_tag))
            entity_count += 1

        for floor in floors:
            level_y = offset_y + floor.level_z_mm
            level = msp.add_line(
                (cursor_x, level_y),
                (cursor_x + width, level_y),
                dxfattribs={"layer": "A-ELEV"},
            )
            level.set_xdata(
                APPID_SCAFFOLD,
                xdata_strings(
                    "ELEVATION_LEVEL",
                    f"sheet_layout=ELEV-{direction}",
                    f"floor_id={floor.floor_id}",
                    f"level_z_mm={floor.level_z_mm:g}",
                    audit_tag,
                ),
            )
            entity_count += 1
            level_tags = xdata_strings(
                "ELEVATION_LEVEL_LABEL",
                f"sheet_layout=ELEV-{direction}",
                f"direction={direction}",
                f"floor_id={floor.floor_id}",
                f"level_z_mm={floor.level_z_mm:g}",
                "source_status=derived_preliminary",
                audit_tag,
            )
            datum = msp.add_lwpolyline(
                [(cursor_x + width + 250.0, level_y),
                 (cursor_x + width + 450.0, level_y + 100.0),
                 (cursor_x + width + 450.0, level_y - 100.0)],
                close=True,
                dxfattribs={"layer": "A-ELEV"},
            )
            datum.set_xdata(APPID_SCAFFOLD, xdata_strings(
                "ELEVATION_LEVEL_DATUM", f"sheet_layout=ELEV-{direction}",
                f"direction={direction}", f"floor_id={floor.floor_id}",
                f"level_z_mm={floor.level_z_mm:g}", audit_tag,
            ))
            level_label = msp.add_text(
                f"FFL L{floor.floor_number} {floor.level_z_mm / 1000.0:+.3f} m",
                dxfattribs={"layer": "A-ANNO", "height": 150.0},
            )
            level_label.set_placement(Vec2(cursor_x + width + 650.0, level_y + 100.0))
            level_label.set_xdata(APPID_SCAFFOLD, level_tags)
            entity_count += 2

        if frozen_roofs:
            has_member_reference = False
            for (plane, solved), structure in zip(frozen_roofs, structures, strict=True):
                edges, surfaces = roof_elevation_projection(solved, direction, facade.project)
                entity_count += _draw_frozen_roof_edges(
                    msp, plane, solved, edges, offset_x=cursor_x, offset_y=offset_y,
                    marker="ELEVATION_ROOF_PROFILE", layout_name=f"ELEV-{direction}",
                    audit_tag=audit_tag, extra=f"direction={direction}",
                )
                entity_count += _draw_roof_source_gaps(
                    msp, plane, solved, layout_name=f"ELEV-{direction}",
                    marker="ELEVATION_ROOF_SOURCE_GAP", offset_x=cursor_x, offset_y=offset_y,
                    structure=structure,
                    audit_tag=audit_tag, frame_report=(frame_reports or {}).get(str(plane["id"])),
                )
                source_refs.append(str(plane.get("id", plane.get("label", "roof"))))
                statuses.append("derived_preliminary")
                trim = plane.get("properties", {}).get("edge_trim")
                if trim is not None:
                    for face in roof_edge_trim_projection(trim, solved, direction, facade.project):
                        entity = msp.add_lwpolyline(
                            [(cursor_x+x, offset_y+y) for x, y in face["polygon"]], close=True,
                            dxfattribs={"layer": "A-ROOF-EDGE", "true_color": 0x262626},
                        )
                        entity.set_xdata(APPID_SCAFFOLD, xdata_strings(
                            "ELEVATION_FASCIA", f"sheet_layout=ELEV-{direction}", f"direction={direction}",
                            f"roof_plane_id={plane.get('id', plane.get('label', 'roof'))}",
                            f"edge_id={face['edge_id']}", f"trim_checksum={trim['checksum']}",
                            f"source_status={trim['source_status']}", audit_tag))
                        entity_count += 1
                else:
                    statuses.append("needs_data")
                    note = msp.add_text("Fascia assembly missing; no inferred edge depth",
                        dxfattribs={"layer": "A-ANNO", "height": 150.0})
                    note.set_placement(Vec2(cursor_x, offset_y - 400))
                    note.set_xdata(APPID_SCAFFOLD, xdata_strings("ELEVATION_FASCIA_GAP",
                        f"sheet_layout=ELEV-{direction}", f"direction={direction}",
                        f"roof_plane_id={plane.get('id', plane.get('label', 'roof'))}", audit_tag))
                    entity_count += 1
                if roof_covering_recipe(str(plane.get("material") or "")) is None:
                    note = msp.add_text("Roof covering profile missing; verify material",
                                        dxfattribs={"layer": "A-ANNO", "height": 150.0})
                    note.set_placement(Vec2(cursor_x, offset_y + max_z + 100))
                    note.set_xdata(APPID_SCAFFOLD, xdata_strings("ELEVATION_ROOF_MATERIAL_GAP",
                        f"sheet_layout=ELEV-{direction}", f"direction={direction}",
                        f"roof_plane_id={plane.get('id', plane.get('label', 'roof'))}", audit_tag))
                    entity_count += 1
                for surface in surfaces:
                    roof_hatch = make_roof_covering_hatch(surface["polygon"], str(plane.get("material") or ""),
                        surface["fall"], course_direction=surface["course"], model_per_paper_mm=50)
                    if roof_hatch is None:
                        statuses.append("needs_data")
                        continue
                    transform_roof_covering_hatch(roof_hatch, Matrix44.translate(cursor_x, offset_y, 0))
                    roof_hatch.dxf.true_color = 0x8C8C8C
                    roof_hatch.set_xdata(APPID_SCAFFOLD, xdata_strings(
                        "ROOF_MATERIAL", "ELEVATION_ROOF_COVERING", f"sheet_layout=ELEV-{direction}",
                        f"direction={direction}", f"face_id={surface['face_id']}",
                        f"roof_plane_id={plane.get('id', plane.get('label', 'roof'))}",
                        f"material={plane.get('material')}", f"recipe={ROOF_RECIPE_VERSION}",
                        f"geometry_sha256={solved['geometry_sha256']}",
                        "source_status=derived_preliminary", audit_tag))
                    msp.add_entity(roof_hatch)
                    entity_count += 1
                if structure is not None:
                    for index, member in enumerate(structure.members):
                        axis = project_roof_member_elevation(member, facade.project)
                        if axis is not None:
                            _draw_projected_roof_member_axis(
                                msp, structure, index, axis, offset_x=cursor_x, offset_y=offset_y,
                                marker=ELEVATION_AXIS_MARKER, layout_name=f"ELEV-{direction}",
                                audit_tag=audit_tag,
                            )
                            has_member_reference = True
                            entity_count += 1
            if has_member_reference:
                _draw_roof_member_legend(msp, f"ELEV-{direction}", audit_tag, section=False)
                entity_count += 1
        else:
            statuses.append("needs_data")
            note = msp.add_text("Roof faces unresolved; no inferred roof profile",
                               dxfattribs={"layer": "A-ANNO", "height": 150.0})
            note.set_placement(Vec2(cursor_x, offset_y + max_z + 100))
            note.set_xdata(APPID_SCAFFOLD, xdata_strings("ELEVATION_ROOF_GAP",
                f"sheet_layout=ELEV-{direction}", f"direction={direction}", audit_tag))
            entity_count += 1

        label = msp.add_text(
            title_text,
            dxfattribs={"layer": "A-ANNO", "height": 400.0},
        )
        label.set_placement(
            Vec2(cursor_x + width / 2.0, offset_y + max_z + 600.0),
            align=TextEntityAlignment.CENTER,
        )
        label.set_xdata(
            APPID_SCAFFOLD,
            xdata_strings(
                "ELEVATION_TITLE",
                f"sheet_layout=ELEV-{direction}",
                f"direction={direction}",
                audit_tag,
            ),
        )
        entity_count += 1
        entity_count += _draw_parapet_regions(
            msp, project_parapet_elevation(parapet_solids or [], facade.project),
            x=cursor_x, y=offset_y, layout=f"ELEV-{direction}", audit_tag=audit_tag, direction=direction,
        )
        entity_count += _draw_terrace_parts(
            msp, terrace_elevation(guards or [], facade), x=cursor_x, y=offset_y,
            layout=f"ELEV-{direction}", audit_tag=audit_tag, direction=direction, source_refs=source_refs,
        )
        entity_count += _draw_entry_parts(msp, entry_scene, facade, x=cursor_x, y=offset_y, audit_tag=audit_tag)
        dimensions = elevation_dimension_sources(floors, facade)
        span_policy = elevation_span_policy(list(entry_elevation(entry_scene, facade)),
                                            min(floor.level_z_mm for floor in floors), facade.width_mm)
        style_name = "SCAFFOLD-DIM-ELEV-1-50"
        if style_name not in msp.doc.dimstyles:
            msp.doc.dimstyles.new(style_name,
                dxfattribs={**elevation_dimstyle_attributes(50), "dimtxsty": "Standard"})
        for source_dimension in dimensions:
            a, b = source_dimension.first, source_dimension.second
            distance = -50*ELEVATION_SPAN_LANES[span_policy] if source_dimension.kind == "wall_span" else (
                16*50 if source_dimension.kind == "wall_height" else 8*50)
            dimension = msp.add_aligned_dim((cursor_x+a[0], offset_y+a[1]),
                (cursor_x+b[0], offset_y+b[1]), distance=distance,
                dimstyle=style_name, dxfattribs={"layer": "A-DIMS"})
            dimension.render()
            dimension.dimension.set_xdata(APPID_SCAFFOLD, xdata_strings("DIM", "ELEVATION_DIMENSION",
                f"dim_id={source_dimension.dim_id}", f"direction={direction}",
                f"dimension_kind={source_dimension.kind}", f"sheet_layout=ELEV-{direction}",
                f"dimension_lane_policy={span_policy}" if source_dimension.kind == "wall_span" else "",
                *(f"source_id={identity}" for identity in source_dimension.source_ids),
                "source_status=derived_preliminary", audit_tag))
            entity_count += 1
        facade_entities = [entity for entity in msp
            if entity.has_xdata(APPID_SCAFFOLD)
            and f"sheet_layout=ELEV-{direction}" in {
                str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD) if tag.code == 1000
            }]
        fit_elevation_gap_notes(facade_entities, 50.0)
        actual_bounds = bbox.extents(facade_entities, fast=False)
        views.append(
            ArchitecturalSheetView(
                layout_name=f"ELEV-{direction}",
                drawing_title=title_text,
                sheet_number=f"A4-{elevation_index:02d}",
                bounds=(
                    min(cursor_x - 700.0, actual_bounds.extmin.x),
                    min(offset_y - 700.0, actual_bounds.extmin.y),
                    max(cursor_x + width + 3500.0, actual_bounds.extmax.x),
                    max(offset_y + max_z + 1100.0, actual_bounds.extmax.y),
                ),
                entity_count=entity_count,
                source_status=_status(statuses),
                source_refs=tuple(source_refs),
                model_kind="building_elevation",
                dimension_sources=tuple(row.proof_entry() for row in dimensions),
            )
        )
        cursor_x += width + 5000.0

    return views
