"""A2 elevations projected from the same frozen host/floor geometry as CAD."""

from __future__ import annotations

import io
import math
from dataclasses import asdict
from typing import Any

from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, box

from app.services.generators.roof_drainage_model import plane_roof_gap_codes
from app.services.generators.architectural_plan_geometry import (
    ELEVATION_WALL_HEAD_GRAY, ELEVATION_WALL_HEAD_LEGEND,
    ElevationFacade, elevation_facades, elevation_opening_spans, wall_geometry,
    elevation_wall_heights, elevation_storey_projection,
    elevation_region_rings,
    elevation_dimension_sources,
)
from app.services.generators.base import BaseGenerator, DXFFloorInput, GeneratorInput, GeneratorResult
from app.services.calculators.stair_access import validate_stair_passage_drawing_sources
from app.services.calculators.vehicle_opening_source import validate_vehicle_opening_sources
from app.services.generators.cad_package_contract import paper_source_status_label
from app.services.generators.drawing_conventions import CONVENTION_VERSION, build_audit_tag, extract_orientation
from app.services.generators.drawing_orientation import resolve_drawing_orientation
from app.services.generators.geometry_loader import validate_frozen_roof_geometry
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.opening_assembly_geometry import (
    opening_facade_detail, GLAZING_GRAY, RECESS_GRAY,
)
from app.services.generators.roof_material_presentation import (
    make_roof_covering_hatch, roof_covering_recipe, roof_covering_segments, roof_elevation_projection,
    roof_edge_trim_projection,
)
from app.services.generators.roof_structure_model import (
    ELEVATION_AXIS_GRAY,
    ELEVATION_AXIS_LEGEND,
    Axis2,
    RoofStructureLayout,
    project_roof_member_elevation,
    validate_roof_structure_layout,
)

_RoofModel = tuple[dict[str, Any], dict[str, Any], RoofStructureLayout | None]


def _wrapped(text: str, width_mm: float, size_mm: float = 2.5) -> list[str]:
    font, size = get_pdf_font_name(), size_mm * mm
    lines, line = [], ""
    for word in str(text).split():
        candidate = f"{line} {word}".strip()
        if line and stringWidth(candidate, font, size) > width_mm * mm:
            lines.append(line)
            line = ""
        for char in (" " if line else "") + word:
            if stringWidth(line + char, font, size) > width_mm * mm:
                lines.append(line)
                line = ""
            line += char
    if line:
        lines.append(line)
    return lines


def _roof_models(input_data: GeneratorInput) -> tuple[list[_RoofModel], list[str]]:
    from app.services.calculators.roof_fitted_joints import assessed_roofs

    roof = input_data.dxf_composition.roof if input_data.dxf_composition else None
    if roof is None or not roof.planes:
        return [], ["ROOF_GEOMETRY_MISSING"]
    models: list[_RoofModel] = []
    gaps: list[str] = []
    reports = assessed_roofs(input_data.dxf_composition)
    for plane in roof.planes:
        properties = plane.get("properties", {})
        solved = properties.get("solved_geometry")
        if solved is None:
            return [], ["ROOF_SOLVED_GEOMETRY_MISSING"]
        solved = validate_frozen_roof_geometry(solved, plane["vertices"])
        models.append((plane, solved, validate_roof_structure_layout(plane)))
        source_gaps = properties.get("gaps", [])
        if not isinstance(source_gaps, (list, tuple)) or any(
            not isinstance(code, str) or not code.strip() for code in source_gaps
        ):
            raise ValueError("Roof source gap codes must be nonempty strings")
        gaps.extend(plane_roof_gap_codes(plane, source_gaps, reports.get(str(plane.get("id")))))
        trim = properties.get("edge_trim")
        if trim is None:
            gaps.append("FASCIA_ASSEMBLY_MISSING")
        else:
            from app.services.calculators.roof_geometry import validate_roof_edge_trim
            validate_roof_edge_trim(trim, solved)
            gaps.append("ROOF_EDGE_ASSEMBLY_PRELIMINARY")
        if roof_covering_recipe(str(plane.get("material") or "")) is None:
            gaps.append("ROOF_COVERING_PROFILE_MISSING")
    return models, gaps


class ElevationGenerator(BaseGenerator):
    def document_code(self) -> str:
        return "A2"

    def document_name(self) -> str:
        return "Building Elevations"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        composition = input_data.dxf_composition
        floors = composition.floors if composition else []
        source_floors = [asdict(floor) for floor in floors]
        unframed_ids = (validate_stair_passage_drawing_sources(
            source_floors, composition.stair_sources if composition else [])
            | validate_vehicle_opening_sources(source_floors))
        # Preflight the complete source before starting any page. Legacy flat
        # openings have no host/floor identity and cannot prove an elevation.
        spans = elevation_opening_spans(floors)
        facades = elevation_facades(floors)
        wall_heights = elevation_wall_heights(floors)
        roof_models, gaps = _roof_models(input_data)
        for facade in facades:
            _slabs, storey_gaps = elevation_storey_projection(facade, wall_heights)
            gaps.extend(storey_gaps)
        if not facades:
            gaps.append("FROZEN_FACADE_SOURCE_MISSING")
        hosts = {str(wall.get("id")) for floor in floors for wall in floor.wall_segments}
        for floor in floors:
            for wall in floor.wall_segments:
                raw = (wall.get("height_mm"), floor.level_z_mm)
                if any(isinstance(value, bool) for value in raw):
                    raise ValueError("Boolean elevation wall dimensions")
                try:
                    raw_height, raw_level = raw
                    if raw_height is None:
                        raise TypeError("Missing wall height")
                    height = float(raw_height)
                    if raw_level is None:
                        raise TypeError("Missing floor level")
                    level = float(raw_level)
                except (TypeError, ValueError) as exc:
                    raise ValueError("Missing elevation wall dimensions") from exc
                if not math.isfinite(height) or not math.isfinite(level) or height <= 0:
                    raise ValueError("Invalid elevation wall dimensions")
            for opening in floor.openings:
                if str(opening.get("host_wall_segment_id")) not in hosts:
                    gaps.append(f"OPENING_HOST_MISSING:{opening.get('id')}")
                elif str(opening["id"]) not in unframed_ids and opening_facade_detail(opening, (0, 0, float(opening["width_mm"]),
                                                     float(opening["height_mm"]))) is None:
                    gaps.append("OPENING_ASSEMBLY_MISSING")
        if len(facades) not in (0, 4):
            gaps.append("FACADE_COVERAGE_INCOMPLETE")
        source_status = "needs_engineer_input" if gaps else "preliminary"
        audit_tag = build_audit_tag(input_data.project_code, input_data.spec_version,
                                    input_data.design_run_id, input_data.export_id)
        buffer = io.BytesIO()
        canvas = pdf_canvas.Canvas(buffer, pagesize=landscape(A3))
        canvas.setTitle(f"Building Elevations - {input_data.project_code}")
        canvas.setAuthor("SCAFFOLD")
        canvas.setCreator("SCAFFOLD")
        canvas.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        canvas.setKeywords(f"SCAFFOLD {CONVENTION_VERSION} {audit_tag}")
        pages = []
        for index, facade in enumerate(facades, start=1):
            if index > 1:
                canvas.showPage()
            pages.append(self._draw_facade(canvas, input_data, floors, facade, spans,
                                           roof_models, index, len(facades), source_status, gaps))
        if not facades:
            self._sheet_frame(canvas, input_data, "NO ELEVATION", 1, 1, None, source_status, gaps)
            self._text(canvas, 25, 160, "FROZEN_FACADE_SOURCE_MISSING", 3)
            self._text(canvas, 25, 151, "Wall, opening host and FFL source required; no guessed placement.")
        canvas.save()
        content = finalize_archival_pdf(buffer.getvalue())
        return GeneratorResult(document_code=self.document_code(), document_name=self.document_name(),
                               file_format="pdf", content=content, file_size_bytes=len(content),
                               metadata={"elevation_view_count": len(facades), "audit_tag": audit_tag,
                                         "convention_version": CONVENTION_VERSION, "sheet_size": "A3",
                                         "source_status": source_status, "gaps": sorted(set(gaps)),
                                         "source_unframed_opening_ids": sorted(unframed_ids),
                                         "projection_source": "frozen_dxf_composition",
                                         "pages": pages})

    @staticmethod
    def _text(canvas: pdf_canvas.Canvas, x: float, y: float, text: str, size_mm: float = 2.5) -> None:
        canvas.setFont(get_pdf_font_name(), size_mm * mm)
        canvas.setFillGray(0.05)
        canvas.drawString(x * mm, y * mm, text)

    def _sheet_frame(self, canvas: pdf_canvas.Canvas, source: GeneratorInput, title: str,
                     index: int, count: int, scale: int | None, status: str, gaps: list[str],
                     *, has_wall_heads: bool = False) -> None:
        canvas.setStrokeGray(.35)
        canvas.setLineWidth(.18 * mm)
        canvas.rect(10 * mm, 10 * mm, 400 * mm, 277 * mm)
        canvas.line(10 * mm, 82 * mm, 410 * mm, 82 * mm)
        self._text(canvas, 20, 272, title, 3.5)
        left = ["NOT FOR CONSTRUCTION", "Preliminary - pending engineer sign-off",
                "Wall/opening dimensions: mm; floor levels: m", "TRACE: source-linked; see export manifest"]
        gap_labels = {"ROOF_GEOMETRY_MISSING": "Roof geometry missing; needs design input",
                      "ROOF_SOLVED_GEOMETRY_MISSING": "Roof faces unresolved; no inferred roof profile",
                      "FROZEN_FACADE_SOURCE_MISSING": "Frozen wall/opening/floor source missing",
                      "FACADE_COVERAGE_INCOMPLETE": "Facade source incomplete; see manifest"}
        gap_labels["OPENING_ASSEMBLY_MISSING"] = "Opening assembly missing; verify frame and leaf source"
        gap_labels["ROOF_COVERING_PROFILE_MISSING"] = "Roof covering profile missing; no guessed material pattern"
        gap_labels["FASCIA_ASSEMBLY_MISSING"] = "Fascia assembly missing; no inferred edge depth"
        gap_labels["ROOF_EDGE_ASSEMBLY_PRELIMINARY"] = "Fascia preliminary; soffit, fixing and priced BOQ pending"
        gap_labels["ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT"] = "Roof structure needs engineer input"
        gap_labels["ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT"] = "Roof drainage needs engineer input"
        gap_labels["ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT"] = "Roof footprint and support envelope need engineer input"
        gap_labels["SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT"] = "Soffit assembly needs engineer input"
        left.extend(gap_labels.get(gap, gap) for gap in sorted(set(gaps))
                    if not gap.startswith(("OPENING_HOST_MISSING:", "FLOOR_SLAB_", "STOREY_JUNCTION_")))
        if any(gap.startswith("FLOOR_SLAB_SOURCE_MISSING:") for gap in gaps):
            left.append("Slab source missing; verify floor thickness")
        if any(gap.startswith("FLOOR_SLAB_OUTLINE_MISSING:") for gap in gaps):
            left.append("Slab outline missing; verify floor boundary")
        if any(gap.startswith("STOREY_JUNCTION_UNRESOLVED:") for gap in gaps):
            left.append("Storey junction unresolved; verify wall/slab assembly")
        missing_hosts = sum(gap.startswith("OPENING_HOST_MISSING:") for gap in set(gaps))
        if missing_hosts:
            left.append(f"Openings without host: {missing_hosts}; placement omitted; see manifest")
        right = ["BUILDING ELEVATIONS", source.project_name or source.project_code or "SCAFFOLD",
                 f"A2 / {title} / SHEET {index} OF {count}",
                 f"SCALE 1:{scale}" if scale else "SCALE N/A - NO PROVEN GEOMETRY",
                 f"SPEC VERSION {source.spec_version}", f"STATUS: {paper_source_status_label(status)}"]
        if has_wall_heads:
            right.append(ELEVATION_WALL_HEAD_LEGEND)
        for x, lines in ((20, left), (220, right)):
            wrapped = [line for text in lines for line in _wrapped(text, 178)]
            if len(wrapped) > 14:
                raise ValueError("Elevation notes exceed reserved band; continuation sheet required")
            for row, line in enumerate(wrapped):
                self._text(canvas, x, 73 - row * 4.2, line)

    def _draw_facade(self, canvas: pdf_canvas.Canvas, source: GeneratorInput, floors: list[DXFFloorInput],
                     facade: ElevationFacade, spans: dict[str, Any],
                     roof_models: list[_RoofModel],
                     index: int, count: int, status: str, gaps: list[str]) -> dict[str, Any]:
        walls = []
        for floor, wall in facade.walls:
            start, end, *_ = wall_geometry(wall)
            left, right = sorted((facade.project(start), facade.project(end)))
            walls.append((left, floor.level_z_mm, right, floor.level_z_mm + float(wall["height_mm"])))
        slabs, _storey_gaps = elevation_storey_projection(facade, elevation_wall_heights(floors))
        roof: list[tuple[float, float, float, float]] = []
        coverings: list[tuple[dict[str, Any], dict[str, Any]]] = []
        fascia_faces = []
        member_axes: list[Axis2] = []
        for plane, solved, structure in roof_models:
            edges, surfaces = roof_elevation_projection(solved, facade.direction, facade.project)
            roof.extend((a[0], a[1], b[0], b[1]) for a, b in edges)
            coverings.extend((plane, surface) for surface in surfaces)
            trim = plane.get("properties", {}).get("edge_trim")
            if trim is not None:
                fascia_faces.extend(roof_edge_trim_projection(trim, solved, facade.direction, facade.project))
            if structure is not None:
                member_axes.extend(axis for member in structure.members
                    if (axis := project_roof_member_elevation(member, facade.project)) is not None)
        head_bounds = [region.bounds for region in facade.wall_head_regions.values()]
        xs = [0., facade.width_mm, *[v for edge in roof for v in (edge[0], edge[2])],
              *[v for bounds in head_bounds for v in (bounds[0], bounds[2])],
              *[x for axis in member_axes for x, _ in axis]]
        zs = [0., *[p[1] for face in fascia_faces for p in face["polygon"]],
              *[v for bounds in head_bounds for v in (bounds[1], bounds[3])],
              *[v for slab in slabs for v in (slab.bounds[1], slab.bounds[3])],
              *[v for wall in walls for v in (wall[1], wall[3])],
              *[v for edge in roof for v in (edge[1], edge[3])],
              *[z for axis in member_axes for _, z in axis]]
        min_x, max_x, min_z, max_z = min(xs), max(xs), min(zs), max(zs)
        # Reserve a 50 mm datum band and header/footer before fitting. Never
        # change world coordinates or print a scale unlike the drawing ratio.
        scale = next((denominator for denominator in (50, 75, 100, 150, 200, 250, 500)
                      if (max_x - min_x) / denominator <= 296
                      and (max_z - min_z) / denominator <= 147), None)
        if scale is None:
            raise ValueError("Elevation exceeds supported sheet scales; detail partition required")
        origin_x = 34 + (296 - (max_x - min_x) / scale) / 2 - min_x / scale
        origin_z = 105 + (147 - (max_z - min_z) / scale) / 2 - min_z / scale
        orientation = extract_orientation(source.spec_json)
        frame = resolve_drawing_orientation(orientation, source.dxf_composition.site_boundary if source.dxf_composition else None)
        self._sheet_frame(canvas, source, facade.title(orientation, orientation_frame=frame),
                          index, count, scale, status, gaps, has_wall_heads=bool(head_bounds))
        canvas.setStrokeGray(0.05)
        canvas.setLineWidth(.35 * mm)
        def draw_region(region: Any, *, fill: bool = False) -> None:
            if region.is_empty:
                return
            if (region.geom_type == "Polygon" and not region.interiors
                    and region.equals(box(*region.bounds))):
                left, bottom, right, top = region.bounds
                canvas.rect((origin_x+left/scale)*mm, (origin_z+bottom/scale)*mm,
                            (right-left)/scale*mm, (top-bottom)/scale*mm,
                            fill=fill, stroke=not fill)
                return
            path = canvas.beginPath()
            found = False
            for ring, _hole in elevation_region_rings(region):
                found = True
                path.moveTo((origin_x+ring[0][0]/scale)*mm, (origin_z+ring[0][1]/scale)*mm)
                for x, z in ring[1:]:
                    path.lineTo((origin_x+x/scale)*mm, (origin_z+z/scale)*mm)
                path.close()
            if found:
                canvas.drawPath(path, stroke=not fill, fill=fill, fillMode=0)
        for _floor, wall in facade.walls:
            draw_region(facade.wall_regions[str(wall["id"])])
        if facade.wall_head_regions:
            canvas.saveState()
            canvas.setStrokeGray(ELEVATION_WALL_HEAD_GRAY)
            canvas.setLineWidth(.18 * mm)
            for region in facade.wall_head_regions.values():
                draw_region(region)
            canvas.restoreState()
        canvas.setLineWidth(.18 * mm)
        for slab in slabs:
            left, bottom, right, top = slab.bounds
            canvas.rect((origin_x+left/scale)*mm, (origin_z+bottom/scale)*mm,
                        (right-left)/scale*mm, (top-bottom)/scale*mm, fill=0, stroke=1)
        selected_hosts = {str(wall["id"]) for _, wall in facade.walls}
        inventory = []
        canvas.setLineWidth(.25 * mm)
        for floor in floors:
            for opening in floor.openings:
                if str(opening.get("host_wall_segment_id")) not in selected_hosts:
                    continue
                opening_id = str(opening["id"])
                first, second, bottom, top = spans[opening_id]
                left, right = sorted((facade.project(first), facade.project(second)))
                visible_host = facade.wall_regions[str(opening["host_wall_segment_id"])]
                aperture = box(left, bottom, right, top).intersection(visible_host)
                if aperture.is_empty or aperture.area <= 1e-6:
                    continue
                draw_region(aperture)
                detail = opening_facade_detail(opening, (left, bottom, right, top))
                if detail is not None:
                    canvas.saveState()
                    canvas.setLineWidth(.18 * mm)
                    for _marker, (x0, z0, x1, z1) in detail.contours:
                        draw_region(box(x0, z0, x1, z1).intersection(visible_host))
                    canvas.setStrokeGray(GLAZING_GRAY)
                    canvas.setLineWidth(.13 * mm)
                    for a, b in detail.glazing:
                        clipped = LineString([a, b]).intersection(visible_host)
                        pieces = list(clipped.geoms) if hasattr(clipped, "geoms") else [clipped]
                        for piece in pieces:
                            if piece.geom_type == "LineString" and piece.length > 1e-6:
                                a, b = piece.coords[0], piece.coords[-1]
                                canvas.line((origin_x+a[0]/scale)*mm, (origin_z+a[1]/scale)*mm,
                                            (origin_x+b[0]/scale)*mm, (origin_z+b[1]/scale)*mm)
                    canvas.setFillGray(RECESS_GRAY)
                    for x0, z0, x1, z1 in detail.tone_bands:
                        draw_region(box(x0, z0, x1, z1).intersection(visible_host), fill=True)
                    canvas.restoreState()
                inventory.append({"opening_id": opening_id, "floor_id": str(floor.floor_id),
                                  "host_wall_id": str(opening["host_wall_segment_id"])})
        canvas.setLineWidth(.35 * mm)
        seen = set()
        for ax, az, bx, bz in roof:
            key = tuple(sorted(((round(ax, 6), round(az, 6)), (round(bx, 6), round(bz, 6)))))
            if key in seen or math.hypot(bx - ax, bz - az) <= 1e-6:
                continue
            seen.add(key)
            canvas.line((origin_x + ax / scale) * mm, (origin_z + az / scale) * mm,
                        (origin_x + bx / scale) * mm, (origin_z + bz / scale) * mm)
        canvas.saveState()
        canvas.setLineWidth(.13 * mm)
        canvas.setStrokeGray(140 / 255)
        for plane, surface in coverings:
            hatch = make_roof_covering_hatch(surface["polygon"], str(plane.get("material") or ""),
                surface["fall"], course_direction=surface["course"], model_per_paper_mm=scale)
            if hatch is None:
                continue
            path = canvas.beginPath()
            for a, b in roof_covering_segments(hatch):
                if a.distance(b) <= 1e-7:
                    continue
                path.moveTo((origin_x + a.x / scale) * mm, (origin_z + a.y / scale) * mm)
                path.lineTo((origin_x + b.x / scale) * mm, (origin_z + b.y / scale) * mm)
            canvas.drawPath(path, stroke=1, fill=0)
        canvas.restoreState()
        canvas.saveState()
        canvas.setStrokeGray(38 / 255)
        canvas.setLineWidth(.25 * mm)
        for face in fascia_faces:
            path = canvas.beginPath()
            first, *rest = face["polygon"]
            path.moveTo((origin_x+first[0]/scale)*mm, (origin_z+first[1]/scale)*mm)
            for x, z in rest:
                path.lineTo((origin_x+x/scale)*mm, (origin_z+z/scale)*mm)
            path.close()
            canvas.drawPath(path, stroke=1, fill=0)
        canvas.restoreState()
        if member_axes:
            self._text(canvas, 20, 260, ELEVATION_AXIS_LEGEND)
            canvas.saveState()
            canvas.setStrokeGray(ELEVATION_AXIS_GRAY)
            canvas.setLineWidth(.13*mm)
            canvas.setDash(2*mm, mm)
            for (ax, az), (bx, bz) in member_axes:
                canvas.line((origin_x+ax/scale)*mm, (origin_z+az/scale)*mm,
                            (origin_x+bx/scale)*mm, (origin_z+bz/scale)*mm)
            canvas.restoreState()
        for floor in floors:
            y = origin_z + floor.level_z_mm / scale
            floor_end = origin_x + facade.width_mm / scale
            canvas.setLineWidth(.13 * mm)
            canvas.line(origin_x * mm, y * mm, (floor_end + 4) * mm, y * mm)
            self._text(canvas, floor_end + 6, y + 1, f"FFL L{floor.floor_number} {floor.level_z_mm / 1000:+.3f} m")
        dimension_sources = elevation_dimension_sources(floors, facade)
        canvas.saveState()
        canvas.setStrokeGray(.05)
        canvas.setFillGray(.05)
        canvas.setLineWidth(.13*mm)
        canvas.setFont(get_pdf_font_name(), 2.5*mm)
        for source_dimension in dimension_sources:
            first, second = source_dimension.first, source_dimension.second
            a = (origin_x+first[0]/scale, origin_z+first[1]/scale)
            b = (origin_x+second[0]/scale, origin_z+second[1]/scale)
            horizontal = source_dimension.kind == "wall_span"
            shift = (0., -8.) if horizontal else (-16. if source_dimension.kind == "wall_height" else -8., 0.)
            start = (a[0]+shift[0], a[1]+shift[1])
            end = (b[0]+shift[0], b[1]+shift[1])
            canvas.line(start[0]*mm, start[1]*mm, end[0]*mm, end[1]*mm)
            for p, q in ((a, start), (b, end)):
                canvas.line(p[0]*mm, p[1]*mm, q[0]*mm, q[1]*mm)
            for p, sign in ((start, 1), (end, -1)):
                path = canvas.beginPath()
                path.moveTo(p[0]*mm, p[1]*mm)
                if horizontal:
                    path.lineTo((p[0]+sign*3)*mm, (p[1]+.5)*mm)
                    path.lineTo((p[0]+sign*3)*mm, (p[1]-.5)*mm)
                else:
                    path.lineTo((p[0]+.5)*mm, (p[1]+sign*3)*mm)
                    path.lineTo((p[0]-.5)*mm, (p[1]+sign*3)*mm)
                path.close()
                canvas.drawPath(path, fill=1, stroke=0)
            canvas.saveState()
            canvas.translate((start[0]+end[0])/2*mm, (start[1]+end[1])/2*mm)
            if not horizontal:
                canvas.rotate(90)
            canvas.drawCentredString(0, 1.5*mm, f"{source_dimension.value_mm:.0f}")
            canvas.restoreState()
        canvas.restoreState()
        canvas.setLineWidth(.18 * mm)
        bar_x, bar_y, bar_w = 20., 89., 5000 / scale
        canvas.line(bar_x * mm, bar_y * mm, (bar_x + bar_w) * mm, bar_y * mm)
        for tick in range(6):
            x = bar_x + 1000 * tick / scale
            canvas.line(x * mm, (bar_y - 1) * mm, x * mm, (bar_y + 1) * mm)
        self._text(canvas, bar_x + bar_w + 4, bar_y - 1, f"5 m / 1:{scale}")
        return {"direction": facade.direction, "scale_denominator": scale,
                "opening_inventory": inventory,
                "dimension_inventory": [row.proof_entry() for row in dimension_sources]}
