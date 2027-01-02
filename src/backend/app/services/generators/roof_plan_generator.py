"""PDF Roof Plan Generator (A7) — roof layout with slopes, ridges, gutters."""

from __future__ import annotations

import io
import logging
import math
from collections.abc import Callable, Sequence
from typing import Any

from app.services.calculators.roof_coverage_source import read_roof_storey_coverage
from app.services.calculators.roof_geometry import DECLARED_ROOF_SOLVERS
from app.services.calculators.stair_geometry import ENCLOSED_STOREYS_RULE
from app.services.generators.document_labels import short_ids
from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.cad_package_contract import paper_source_status_label
from app.services.generators.drawing_conventions import (
    CONVENTION_VERSION,
    DEFAULT_DRAWING_SCALE,
    PLAN_DRAWING_SCALES,
    SHEET_MARGIN_MM,
    TITLE_BLOCK_HEIGHT_MM,
    TITLE_BLOCK_WIDTH_MM,
    build_audit_tag,
    choose_sheet_orientation,
    paper_size_pt,
    select_plan_drawing_scale,
    visible_audit_tag,
)
from app.services.generators.geometry_loader import (
    GeometryData,
    RoofPlane,
    load_geometry,
    roof_drainage_layout_source,
    validate_frozen_roof_geometry,
)
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_design_system import (
    INK_PRIMARY,
    SLATE_HEADER,
    adaptive_sheet_viewport_mm,
    draw_dated_issue_footer,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    draw_go_eng_view_title,
    humanize_status_label,
    fascia_budget_note, humanize_warning,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.roof_bearing_model import validate_roof_bearings
from app.services.generators.roof_drainage_model import (
    effective_roof_gap_codes,
    outlet_capacity_note_lines,
    validate_roof_drainage_layout,
)
from app.services.generators.roof_material_presentation import (
    fit_declared_roof_slope_arrow,
    make_roof_covering_hatch,
    roof_covering_note,
    roof_covering_recipe,
    roof_covering_segments,
    roof_plan_material_visibility,
)
from app.services.generators.roof_structure_model import validate_roof_structure_layout
from app.services.generators.sanitary_route_model import (
    SanitaryRouteModelError,
    build_sanitary_route_model,
)
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as pdf_canvas
from shapely import get_parts, union_all
from shapely.geometry import LineString, MultiPolygon, Polygon, box
from shapely.ops import unary_union

logger = logging.getLogger("scaffold.generators.roof_plan_pdf")

MM_PER_M = 1000.0


def _parapet_coping_outlines_mm(
    snapshot: dict[str, Any], roofs: list[tuple[RoofPlane, dict[str, Any]]],
) -> list[list[tuple[float, float]]]:
    """Project the top outlines of the same coping sections as the IFC."""
    # The scene compiler loads other drawing generators during initialization.
    from app.services.bim_lapin.scene_compiler import (
        PARAPET_COPING_WIDTH_M,
        parapet_plan_spans_m,
    )

    arch = snapshot.get("architecture_geometry") or snapshot.get("_architecture_geometry_snapshot") or {}
    if not isinstance(arch, dict):
        return []
    roof_rows = (arch.get("ancillary_geometry") or {}).get("roof_planes") or []
    by_id = {str(row.get("id")): row for row in roof_rows}
    outlines = []
    for roof, solved in roofs:
        row = by_id.get(str(roof.roof_plane_id))
        if row is None:
            continue
        spans = parapet_plan_spans_m(snapshot, row)
        if not spans:
            continue
        source = (row.get("properties") or {}).get("solved_geometry") or {}
        if source.get("geometry_sha256") != solved.get("geometry_sha256"):
            raise ValueError("A7 parapet belongs to a different frozen roof geometry")
        for _, (sx, sy), (ex, ey), _, coping_length in spans:
            half_width = PARAPET_COPING_WIDTH_M / 2
            half_length = coping_length / 2
            actual_length = math.hypot(ex - sx, ey - sy)
            ux, uy = (ex - sx) / actual_length, (ey - sy) / actual_length
            cx, cy = (sx + ex) / 2, (sy + ey) / 2
            outlines.append([
                (MM_PER_M * (cx + a * ux * half_length - b * uy * half_width),
                 MM_PER_M * (cy + a * uy * half_length + b * ux * half_width))
                for a, b in ((-1, -1), (-1, 1), (1, 1), (1, -1))
            ])
    return outlines


def _draw_overview_references(
    canvas: pdf_canvas.Canvas, snapshot: dict[str, Any],
    roofs: list[tuple[RoofPlane, dict[str, Any]]],
    project: Callable[[Sequence[float]], tuple[float, float]],
    bounds: tuple[float, float, float, float], grid_label_pt: float,
    grid_stations: dict[str, list[float]], leader_lane_mm: float,
) -> tuple[bool, bool]:
    geometry = snapshot.get("architecture_geometry") or {}
    ancillary = geometry.get("ancillary_geometry") or {}
    min_x, min_y, max_x, max_y = bounds
    drew_grid = False
    drew_wall = False
    canvas.saveState()
    canvas.setStrokeColorRGB(.49, .57, .64)
    canvas.setFillColorRGB(.24, .30, .36)
    canvas.setLineWidth(.13 * mm)
    canvas.setFont(_font(bold=True), grid_label_pt)
    for grid in ancillary.get("structural_grids_v2") or ancillary.get("structural_grids") or ():
        axis, label, position_m = grid.get("axis_direction"), grid.get("axis_label"), grid.get("position_m")
        if not isinstance(label, str) or not label.strip() or not isinstance(position_m, (int, float)):
            continue
        position = position_m * MM_PER_M
        if axis == "X" and min_x <= position <= max_x:
            start, end = project((position, min_y)), project((position, max_y))
            bubble = (end[0], end[1] + 2.8 * mm)
        elif axis == "Y" and min_y <= position <= max_y:
            start, end = project((min_x, position)), project((max_x, position))
            bubble = (start[0] - (4.0 + leader_lane_mm) * mm, start[1])
        else:
            continue
        grid_stations[axis].append(start[0] if axis == "X" else start[1])
        canvas.setDash([3.0 * mm, 1.25 * mm, .55 * mm, 1.25 * mm])
        canvas.line(*start, *end)
        canvas.setDash()
        canvas.circle(*bubble, 1.8 * mm, stroke=1, fill=0)
        canvas.drawCentredString(bubble[0], bubble[1] - .95 * mm, label)
        drew_grid = True

    floor_for_roof = {str(plane["id"]): plane["floor_id"] for plane in ancillary.get("roof_planes", ())}
    coverage_by_floor: dict[Any, list[Polygon]] = {}
    for roof, solved in roofs:
        floor_id = floor_for_roof.get(str(roof.roof_plane_id))
        if floor_id is not None:
            coverage_by_floor.setdefault(floor_id, []).append(Polygon([
                (x, y) for x, y, _ in solved["boundary_mm"]
            ]))
    masks = {floor: union_all(polygons) for floor, polygons in coverage_by_floor.items()}
    canvas.setStrokeColorRGB(.25, .30, .34)
    canvas.setLineWidth(.23 * mm)
    canvas.setDash(2.8 * mm, 1.6 * mm)
    for wall in geometry.get("walls", ()):
        mask = masks.get(wall.get("floor_id"))
        if mask is None or wall.get("is_exterior") is not True:
            continue
        segment = LineString([
            (wall["start_x_m"] * MM_PER_M, wall["start_y_m"] * MM_PER_M),
            (wall["end_x_m"] * MM_PER_M, wall["end_y_m"] * MM_PER_M),
        ])
        for part in get_parts(segment.intersection(mask)):
            if part.geom_type == "LineString" and part.length > 0:
                canvas.line(*project(part.coords[0]), *project(part.coords[-1]))
                drew_wall = True
    canvas.restoreState()
    return drew_grid, drew_wall


def _font(bold: bool = False) -> str:
    return get_pdf_font_name(bold=bold)


def _open_to_sky(zones: Sequence[dict[str, Any]], solved: dict[str, Any]) -> list[MultiPolygon]:
    """Coverage of every storey that the solved roof outline leaves without a roof."""
    roof = Polygon([point[:2] for point in solved["boundary_mm"]])
    rows = []
    for zone in zones:
        whole = unary_union([Polygon(region["exterior_mm"], region["holes_mm"]) for region in zone["regions"]])
        rest = whole.difference(roof)
        # Drop slivers that only come from rounded levels and corners.
        rows.append(MultiPolygon([p for p in getattr(rest, "geoms", [rest]) if p.geom_type == "Polygon" and p.area >= 1e4]))
    return rows


def _hatch_open_area(c: pdf_canvas.Canvas, area: Any, on_paper: Callable[[Sequence[float]], tuple[float, float]]) -> None:
    """Diagonal lines every 400 mm. The coverage outline below keeps its own line weight."""
    if area.is_empty:
        return
    x0, y0, x1, y1 = area.bounds
    c.saveState()
    c.setStrokeColorRGB(.70, .30, .16)
    c.setLineWidth(0.13 * mm)
    for index in range(1, math.ceil((x1 - x0 + y1 - y0) / 400)):
        start = x0 + index * 400
        cut = LineString([(start, y0), (start - (y1 - y0), y1)]).intersection(area)
        for part in getattr(cut, "geoms", [cut]):
            if part.geom_type == "LineString" and part.length > 0:
                c.line(*on_paper(part.coords[0]), *on_paper(part.coords[-1]))
    c.restoreState()


class RoofPlanGenerator(BaseGenerator):
    """Generate an A3 landscape PDF showing roof layout with slopes and ridges."""

    def document_code(self) -> str:
        return "A7"

    def document_name(self) -> str:
        return "Roof Plan"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        buf = io.BytesIO()
        geo = input_data.geometry_data or load_geometry(input_data.spec_json)
        # Adaptive A3 Portrait/Landscape from actual roof boundary footprint
        rxs: list[float] = []
        rys: list[float] = []
        for rp in geo.roof_planes:
            if rp.solved_geometry and rp.solved_geometry.get("boundary_mm"):
                for pt in rp.solved_geometry["boundary_mm"]:
                    rxs.append(float(pt[0]))
                    rys.append(float(pt[1]))
            else:
                for v in rp.boundary_vertices:
                    rxs.append(float(v[0]) * MM_PER_M)
                    rys.append(float(v[1]) * MM_PER_M)
        sheet_orientation = (
            choose_sheet_orientation(max(rxs) - min(rxs), max(rys) - min(rys))
            if rxs and rys
            else "landscape"
        )
        page_size = paper_size_pt("A3", sheet_orientation)
        c = pdf_canvas.Canvas(buf, pagesize=page_size)

        audit_tag = build_audit_tag(
            input_data.project_code,
            input_data.spec_version,
            input_data.design_run_id,
            input_data.export_id,
        )
        c.setTitle(f"Roof Plan - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        c.setKeywords(f"SCAFFOLD {CONVENTION_VERSION} {audit_tag}")

        is_prelim = self.is_preliminary(input_data.spec_json)
        roof_boundary_count = sum(len(rp.boundary_vertices) for rp in geo.roof_planes)
        source_checks = {
            "roof_planes": len(geo.roof_planes) > 0,
            "roof_plane_boundary_vertices": roof_boundary_count > 0,
        }
        source_status = self._compute_source_status(
            source_checks,
            geo=geo,
            required_source_tables=(
                "roof_planes",
                "roof_plane_boundary_vertices",
            ),
        )
        from app.services.calculators.roof_fitted_joints import assessed_roofs

        frame_reports = assessed_roofs(input_data.dxf_composition)
        for roof in geo.roof_planes:
            report = frame_reports.get(str(roof.roof_plane_id))
            if report and (roof.solved_geometry or {}).get("geometry_sha256") != report["fitted_joints"]["roof_geometry_sha256"]:
                raise ValueError("ROOF_JOINT_ASSESSMENT: A7 geometry differs from assessed roof")
        if any(effective_roof_gap_codes((*roof.gaps, *(roof.solved_geometry or {}).get("gaps", ())),
                   roof.drainage_hydraulics, frame_reports.get(str(roof.roof_plane_id))) for roof in geo.roof_planes):
            source_status = "needs_engineer_input"
        source_data_contract = {
            "document_code": self.document_code(),
            "source_status": source_status,
            "data_present": all(source_checks.values()),
            "required_sources": {
                "roof_planes": len(geo.roof_planes),
                "roof_plane_boundary_vertices": roof_boundary_count,
            },
            "geometry_source_status": getattr(geo, "source_status", "preliminary"),
            "db_row_statuses": getattr(geo, "db_row_statuses", {}),
        }
        layouts = [layout for roof in geo.roof_planes
                   if (layout := validate_roof_drainage_layout(roof_drainage_layout_source(roof))) is not None]
        if layouts:
            source_data_contract["drainage_layouts"] = [{
                "roof_plane_id": layout.roof_plane_id, "layout_sha256": layout.layout_sha256,
                "roof_geometry_sha256": layout.roof_geometry_sha256,
                "source_status": layout.source_status, "scope": "plan_geometry_not_hydraulic_approval",
                "gutters": len(layout.gutters), "outlets": len(layout.outlets),
                "flow_paths": len(layout.flow_paths),
            } for layout in layouts]

        self._draw_roof_sheet(
            c=c,
            page_size=page_size,
            input_data=input_data,
            audit_tag=audit_tag,
            is_prelim=is_prelim,
            source_status=source_status,
            geo=geo,
            frame_reports=frame_reports,
        )

        composition = input_data.dxf_composition
        if composition is not None and composition.roof is not None:
            pdf_geometry = {roof.roof_plane_id: roof.solved_geometry for roof in geo.roof_planes}
            coverage_sheets = []
            for plane in composition.roof.planes:
                coverage = read_roof_storey_coverage(plane)
                if coverage is None:
                    continue
                solved = pdf_geometry.get(coverage["roof_plane_id"])
                if solved is None or solved.get("geometry_sha256") != coverage["roof_geometry_sha256"]:
                    raise ValueError("A7 roof coverage refers to a different frozen roof")
                c.showPage()
                scale = self._draw_storey_coverage_page(c, page_size, coverage, audit_tag, input_data, solved)
                coverage_sheets.append({
                    "roof_plane_id": coverage["roof_plane_id"],
                    "coverage_sha256": coverage["coverage_sha256"],
                    "scope": coverage["scope"],
                    "floor_ids": [zone["floor_id"] for zone in coverage["zones"]],
                    "open_to_sky_m2": [round(part.area / 1e6, 3) for part in _open_to_sky(coverage["zones"], solved)],
                    "page": c.getPageNumber(), "scale": scale,
                })
            if coverage_sheets:
                source_data_contract["storey_coverage"] = coverage_sheets

        spec = input_data.spec_json
        if spec.get("roof_review_version") == 1:
            from app.services.calculators import hip_roof_frame
            from app.services.calculators.roof_draft_design import verify_roof_purlin_check
            from app.services.calculators.roof_drainage_draft import without_verified_eave_drainage

            frozen_geometry = spec["architecture_geometry"]
            without_verified_eave_drainage(frozen_geometry)
            civil_v2 = (input_data.calc_results.get("civil") or {}).get("civil_v2")
            verified_purlin = verify_roof_purlin_check(civil_v2, frozen_geometry) if civil_v2 is not None else None
            sheets = []
            for source_roof in frozen_geometry["ancillary_geometry"]["roof_planes"]:
                design = source_roof["properties"].get("draft_design")
                plane_purlins: list[dict[str, Any]] = []
                if spec.get("hip_roof_framing"):
                    design = hip_roof_frame.read(spec)
                if design and verified_purlin is not None:
                    plane_purlins = [row for row in verified_purlin["checks"]
                                     if row["roof_plane_id"] == str(source_roof["id"])]
                if design:
                    sheets.append(
                        self._draw_frame_review(
                            c, page_size, audit_tag, input_data, source_roof, design,
                            purlin_checks=plane_purlins,
                        )
                    )
            if sheets:
                source_data_contract["roof_review"] = sheets
                sources = " ".join(dict.fromkeys(sheet["sha256"] for sheet in sheets))
                c.setKeywords(f"SCAFFOLD {CONVENTION_VERSION} {audit_tag} {sources}")
            from app.services.generators.roof_support_sheets import draw_roof_support_sheets

            supports = draw_roof_support_sheets(c, page_size, audit_tag, input_data)
            if supports is not None:
                source_data_contract["roof_supports"] = supports
        from app.services.generators.solar_reserve_sheet import draw_solar_reserve

        reserve = draw_solar_reserve(c, page_size, audit_tag, input_data)
        if reserve is not None:
            source_data_contract["solar_reserve"] = reserve
        page_count = c.getPageNumber()
        c.save()
        buf.seek(0)
        content = finalize_archival_pdf(buf.getvalue())
        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format="pdf",
            content=content,
            file_size_bytes=len(content),
            metadata={
                "roof_plane_count": len(geo.roof_planes),
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_orientation": sheet_orientation,
                "sheet_count": page_count,
                "source_status": source_status,
                "source_data_contract": source_data_contract,
            },
        )

    def _draw_frame_review(
        self, c: pdf_canvas.Canvas, page_size: tuple[float, float], audit_tag: str,
        data: GeneratorInput, roof: dict[str, Any], frame: dict[str, Any],
        *, purlin_checks: Sequence[dict[str, Any]] = (),
    ) -> dict[str, Any]:
        from collections import defaultdict

        props = roof["properties"]
        solved = props["solved_geometry"]
        positions = solved["boundary_mm"]
        x0, x1 = min(p[0] for p in positions), max(p[0] for p in positions)
        y0, y1 = min(p[1] for p in positions), max(p[1] for p in positions)
        orientation = "portrait" if page_size[1] > page_size[0] else "landscape"
        w, h, _, _ = adaptive_sheet_viewport_mm("A3", orientation)
        scale = select_plan_drawing_scale(
            (x0, y0, x1, y1), viewport_width_mm=w - 20, viewport_height_mm=h - 46,
        )
        c.showPage()
        plan, panel, typo = draw_go_eng_hybrid_sheet_chrome(
            c, *page_size, project_name=data.project_name, project_code=data.project_code,
            drawing_title_th="ผังแนวโครงหลังคาและจุดตรวจ", drawing_title_en="ROOF FRAMING REVIEW",
            scale_text=f"1:{scale}", sheet_no=f"A7/{c.getPageNumber()}",
            sheet_tag="A3P" if orientation == "portrait" else "A3L", short_ref=short_audit_ref(audit_tag),
            status_text="PRELIMINARY / REVIEW",
        )
        from app.services.generators.house_locator import build_house_locator_context, draw_chrome_house_locator

        loc_ctx = build_house_locator_context(data.spec_json, data.calc_results, data.dxf_composition)
        draw_chrome_house_locator(c, page_size, loc_ctx, sheet_no=f"A7/{c.getPageNumber()}", floor_number=99)
        left, bottom, width, height = plan

        def project(p: Sequence[float]) -> tuple[float, float]:
            return (left + width / 2 + (p[0] - (x0+x1)/2) * mm / scale,
                    bottom + height / 2 + (p[1] - (y0+y1)/2) * mm / scale)

        c.saveState()
        c.setStrokeColorRGB(.46, .53, .57)
        c.setLineWidth(.20*mm)
        c.setDash(3, 2)
        for a, b in zip(positions, positions[1:] + positions[:1]):
            c.line(*project(a), *project(b))
        c.setDash()
        groups: dict[tuple[str, str, int], list[float]] = defaultdict(list)
        for part in frame["members"]:
            groups[part["role"], part["section"], part["plies"]].append(part["length_mm"])
        for member in sorted(frame["members"], key=lambda m: "purlin" not in m["role"]):
            role = member["role"]
            purlin = "purlin" in role
            rafter = "rafter" in role
            c.setStrokeColorRGB(*((.32, .56, .62) if purlin else (.09, .22, .34) if rafter else (.69, .32, .12)))
            c.setLineWidth((.18 if purlin else .32 if rafter else .55)*mm)
            a, b = member["axis_mm"]
            c.line(*project(a), *project(b))
        # REF46: Draw gable crossed X-bracing rods (BR-01..) with exact start/end anchors, clearly distinct from concrete ring beams RB-*
        from app.services.calculators.roof_structure import bracing_plan_rods

        bracing_rods = bracing_plan_rods(roof, frame)
        if bracing_rods:
            c.saveState()
            c.setStrokeColorRGB(0.06, 0.50, 0.36)
            c.setFillColorRGB(0.06, 0.50, 0.36)
            c.setLineWidth(0.35 * mm)
            c.setDash(4, 2)
            for rod in bracing_rods:
                pa = project(rod["start_mm"])
                pb = project(rod["end_mm"])
                c.line(*pa, *pb)
                c.setDash()
                c.circle(pa[0], pa[1], 0.85 * mm, stroke=0, fill=1)
                c.circle(pb[0], pb[1], 0.85 * mm, stroke=0, fill=1)
                c.setDash(4, 2)
            c.setDash()
            c.setFont(_font(True), max(5.8, typo.min_label - 0.6))
            for rod in bracing_rods[::2]:
                pa, pb = project(rod["start_mm"]), project(rod["end_mm"])
                c.drawCentredString((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2 + 1.5 * mm, rod["code"])
            c.restoreState()
        c.setStrokeColorRGB(.42, .18, .5)
        c.setLineWidth(.35*mm)
        grid = frame.get("upper_grid_mm") or [
            (col["id"], col["x_mm"], col["y_mm"]) for col in frame.get("columns", [])
        ]
        for _, x, y in grid:
            if x0 <= x <= x1 and y0 <= y <= y1:
                c.circle(*project((x, y)), 1.35*mm, stroke=1, fill=0)
        # Dimension the projected eave envelope. Keep the scale bar external to the axes.
        west, south = project((x0, y0))
        _, north = project((x1, y1))
        c.setFont(_font(), typo.min_label)
        c.setLineWidth(.18*mm)
        c.setStrokeGray(.25)
        c.setFillGray(.16)
        for tx, ty, rotation, length in ((west, north+6*mm, 0, x1-x0), (west-6*mm, south, 90, y1-y0)):
            c.saveState()
            c.translate(tx, ty)
            c.rotate(rotation)
            span = length * mm / scale
            c.line(0, 0, span, 0)
            for x in (0., span):
                c.line(x, -5*mm, x, 1.5*mm)
                c.line(x-mm, -mm, x+mm, mm)
            c.drawCentredString(span/2, 1.5*mm, f"{length:,.0f} mm")
            c.restoreState()
        bar = 1000*mm/scale
        for index in range(3):
            c.rect(left+width-3*bar+index*bar, bottom+6*mm, bar, 1.8*mm, stroke=1, fill=index % 2)
        c.drawRightString(left + width, bottom + 10*mm, "0    /    3 m")
        digest = frame.get("sha256") or frame["checksum"]
        c.setFillColorRGB(.09, .22, .34)
        c.setFont(_font(True), typo.body)
        c.drawString(left, bottom + height - 7*mm,
                     f'{solved["roof_family"].upper()}   /   {len(frame["members"])} AXES   /   {frame["steel_kg"]:.1f} kg')
        c.setFont(_font(), typo.min_label)
        c.drawString(left, bottom + height - 14*mm, f'SOURCE   {digest[:8]}   /   {x1-x0:.0f} x {y1-y0:.0f} mm')
        c.drawString(left, bottom + 12*mm, "BLUE   Purlins     NAVY   Rafters     OCHRE   Carriers" + ("     GREEN DASH   BR-01.. Bracing Ø12" if bracing_rods else ""))
        c.drawString(left, bottom + 5*mm, "PRELIMINARY   /   Confirm restraints, connections and load paths")
        c.restoreState()
        px, py, pw, ph = panel
        basis = frame["basis"]
        use = max(max(row["utilization"].values()) for row in frame["checks"])
        notes = ["Axis count / plies x section / net steel length"]
        for (role, section, plies), lengths in sorted(groups.items()):
            notes.append(f'{role.replace("_", " ")}  /  {len(lengths)}  /  {plies}x {section}  /  '
                         f'{math.fsum(lengths)*plies/1000:.2f} m')
        notes.append("Violet circles indicate column grid only")
        if frame.get("faces"):
            loads = basis["gravity_defaults_kn_m2"]
            notes.extend(["Primary carriers pending analysis",
                          f'Cover {loads["covering_dead"]:g} kPa on slope',
                          f'Equipment {loads["permanent_equipment"]:g} / live {loads["ordinary_roof_live"]:g} kPa on plan'])
            notes.append("Face / rafter spacing in plan / purlin pitch on slope")
            for face in frame["faces"]:
                notes.append(f'{face["face"]}   /   {face["spacing_mm"]:.1f} mm   /   {face["pitch_mm"]:.1f} mm')
        for pchk in purlin_checks:
            notes.append(
                f'{pchk["role"].replace("_", " ")}  /  {pchk["section_name"]} '
                f'Fy {pchk["material"]["fy_mpa"]:g} MPa  /  '
                f'span {pchk["support_span_mm"]:.3f} / L {pchk["checked_length_mm"]:.3f} mm  /  '
                f'u {pchk["governing_utilization"]:.4f}'
            )
        if bracing_rods:
            notes.append(f"Bracing {bracing_rods[0]['code']}–{bracing_rods[-1]['code']}  /  {len(bracing_rods)}x Ø12 SR24 rods (distinct from RC ring beams RB-*)")
        notes.extend([f'Screened members  /  max ratio {use:.3f}',
                      "Check section strength and deflection" if not all(r["passes"] for r in frame["checks"])
                      else "Section screen only", f'Assumed uplift {basis["wind_uplift_kpa"]:.2f} kPa',
                      *([f'Wind {basis["wind"]["source"]}'] if basis.get("wind") else [])])
        draw_go_eng_panel_notes(c, px, py+ph, pw, section_title="MEMBERS", notes=notes, typo=typo, min_y=py)
        plan_page = c.getPageNumber()
        c.showPage()
        plan, panel, typo = draw_go_eng_hybrid_sheet_chrome(
            c, *page_size, project_name=data.project_name, project_code=data.project_code,
            drawing_title_th="แรงยกและน้ำฝนรายผืน", drawing_title_en="UPLIFT AND RUNOFF REVIEW",
            scale_text="NTS", sheet_no=f"A7/{c.getPageNumber()}",
            sheet_tag="A3P" if orientation == "portrait" else "A3L", short_ref=short_audit_ref(audit_tag),
            status_text="PRELIMINARY / REVIEW",
        )
        px, py, pw, ph = panel
        source = props["drainage_hydraulics"]
        intensity = source["rainfall_intensity_mm_h"]
        coeff = source["runoff_coeff"]
        capacities = {r["outlet_id"]: r["capacity_lpm"] for r in source["outlet_capacities"]}
        face_area = {r["id"]: r["plan_area_m2"] for r in solved["faces"]}
        rain: list[list[str]] = []
        for path in props["drainage_layout"]["flow_paths"]:
            outlet = path["outlet_id"]
            area = face_area[path["roof_face_id"]]
            rain.append([outlet, f"{area:.2f}", f"{area * coeff * intensity / 60:.2f}",
                         f"{area * coeff * 200 / 60:.2f}", f"{capacities[outlet]:.2f}"])
        uplift: list[list[str]] = []
        for check in frame["checks"]:
            reactions = check.get("support_reactions_kn", {}).get("0.9D-1.6Wu")
            if reactions:
                uplift.append([check["role"].replace("_", " "), check["section"],
                               f'{check["length_mm"]:.0f}', *[f"{v:.3f}" for v in reactions]])
        left, bottom, width, height = plan
        y = bottom + height - 9*mm
        c.saveState()
        c.setFont(_font(True), typo.body)
        c.setFillColorRGB(.09, .22, .34)
        c.drawString(left, y, f'{solved["roof_family"].upper()}   /   SOURCE   {digest[:8]}')
        y -= 15*mm
        for title, labels, values in (
            ("01    NORMAL REACTIONS    /    0.9D - 1.6Wu",
             ["Member", "Section", "L mm", "A kN", "B kN"], uplift),
            ("02    RUNOFF    /    LITRES PER MINUTE",
             ["Outlet", "Plan m2", f"{intensity:g} mm/h", "200 mm/h", "Inlet cap."], rain),
        ):
            c.setFillColorRGB(.09, .22, .34)
            c.setFont(_font(True), typo.body)
            c.drawString(left, y, title)
            y -= 10*mm
            for index, line in enumerate([labels, *values]):
                if y < bottom + 4*mm:
                    raise ValueError("A7 reaction schedule exceeds printable area")
                c.setFillColorRGB(*((.09, .22, .34) if index == 0 else (.92, .95, .96) if index % 2 else (1., 1., 1.)))
                c.rect(left, y - 2.5*mm, width, 8.5*mm, fill=1, stroke=0)
                c.setFillGray(1 if index == 0 else .10)
                c.setFont(_font(index == 0), typo.min_label)
                for fraction, value in zip((.015, .31, .56, .70, .85), line, strict=True):
                    c.drawString(left + fraction*width, y, value)
                y -= 8.5*mm
            y -= 10*mm
        c.restoreState()
        seat_notes = [
            f'{seat["kind"].replace("_", " ")} at {seat["row_mm"]:.0f} mm  /  '
            f'{seat["line_reaction_kn_m"]["0.9D-1.6Wu"]:.3f} kN/m'
            for seat in frame.get("seats", ()) if "line_reaction_kn_m" in seat
        ]
        for row in frame["checks"]:
            if "line_load_kn_m" in row:
                from app.services.calculators.roof_uplift_review import line_beam_reaction_kn

                reaction = line_beam_reaction_kn(row)
                seat_notes.append(f'{row["role"].replace("_", " ")}  /  {reaction:.3f} kN per end, simple span')
        draw_go_eng_panel_notes(
            c, px, py+ph, pw, section_title="DESIGN BASIS",
            notes=[f'Assumed wind uplift {basis["wind_uplift_kpa"]:.2f} kPa',
                   *([f'Wind {basis["wind"]["source"]}. Purlins at the roof corner '
                      f'{basis["wind"]["purlin_kpa"][1]:.2f} kPa'] if basis.get("wind") else []),
                   "Negative values indicate uplift at the screened supports.", *seat_notes,
                   "Reactions exclude unanalysed joints. Anchor selection pending site wind and substrate.",
                   f"Q = C i A / 60   C = {coeff:g}", f"Draft rainfall {intensity:g} mm/h. 200 mm/h sensitivity only.",
                   "Inlet capacity excludes downstream limits. Verify local rain, overflow and receiving drain."],
            typo=typo, min_y=py,
        )
        return {
            "roof_plane_id": roof["id"], "sha256": digest, "scale": scale, "frame_page": plan_page,
            "review_page": c.getPageNumber(), "runoff_lpm": rain, "normal_reactions_kn": uplift,
            "support_notes": seat_notes,
            **({"bracing_rods": bracing_rods} if bracing_rods else {}),
            **({"purlin_checks": list(purlin_checks)} if purlin_checks else {}),
        }

    def _draw_storey_coverage_page(
        self, c: pdf_canvas.Canvas, page_size: tuple[float, float],
        coverage: dict[str, Any], audit_tag: str, input_data: GeneratorInput, solved: dict[str, Any],
    ) -> int:
        """Plot the exact frozen coverage polygons, without rendering roof faces."""
        zones = coverage["zones"]
        points = [point for zone in zones for region in zone["regions"] for point in region["exterior_mm"]]
        min_x, max_x = min(point[0] for point in points), max(point[0] for point in points)
        min_y, max_y = min(point[1] for point in points), max(point[1] for point in points)
        eaves = solved.get("eaves") or []
        view_points = points + [point for edge in eaves for point in edge]
        vx, vy = min(p[0] for p in view_points), min(p[1] for p in view_points)
        ux, uy = max(p[0] for p in view_points), max(p[1] for p in view_points)
        geometry = input_data.spec_json.get("architecture_geometry") or {}
        room_points: dict[str, list[tuple[int, float, float]]] = {}
        for vertex in geometry.get("boundaries", ()):
            room_points.setdefault(vertex["room_id"], []).append((
                vertex["vertex_order"], vertex["x_m"] * 1000, vertex["y_m"] * 1000,
            ))
        orientation = "portrait" if page_size[1] > page_size[0] else "landscape"
        width, height, _, _ = adaptive_sheet_viewport_mm("A3", orientation)
        scale = select_plan_drawing_scale(
            (vx, vy, ux, uy), viewport_width_mm=width - 24, viewport_height_mm=height - 32,
        )
        plan, panel, typo = draw_go_eng_hybrid_sheet_chrome(
            c, *page_size, project_name=input_data.project_name, project_code=input_data.project_code,
            drawing_title_th="พื้นที่ปกคลุมหลังคารายชั้น", drawing_title_en="ROOF COVERAGE BY STOREY",
            scale_text=f"1:{scale}", sheet_no=f"A7/{c.getPageNumber()}",
            sheet_tag="A3P" if orientation == "portrait" else "A3L", short_ref=short_audit_ref(audit_tag),
            status_text="PRELIMINARY COVERAGE",
        )
        left, bottom, plan_width, plan_height = plan
        origin_x = left + plan_width / 2 - (vx + ux) / (2 * scale) * mm
        origin_y = bottom + (plan_height + 12 * mm) / 2 - (vy + uy) / (2 * scale) * mm

        def point_on_paper(point: Sequence[float]) -> tuple[float, float]:
            return origin_x + point[0] / scale * mm, origin_y + point[1] / scale * mm

        colors = ((.82,.88,.91), (.94,.86,.72), (.85,.91,.80), (.91,.84,.89))
        uncovered = _open_to_sky(zones, solved)
        c.setStrokeColorRGB(.19, .22, .25)
        c.setLineWidth(.25*mm)
        for index, zone in enumerate(zones):
            c.setFillColorRGB(*colors[index % len(colors)])
            for region in zone["regions"]:
                path = c.beginPath()
                for first, *rest in [region["exterior_mm"], *region["holes_mm"]]:
                    path.moveTo(*point_on_paper(first))
                    for point in rest:
                        path.lineTo(*point_on_paper(point))
                    path.close()
                c.drawPath(path, stroke=1, fill=1, fillMode=0)
                _hatch_open_area(c, uncovered[index].intersection(Polygon(region["exterior_mm"], region["holes_mm"])),
                                 point_on_paper)
                c.saveState()
                c.clipPath(path, stroke=0, fill=0, fillMode=0)
                c.setStrokeGray(0.48)
                c.setLineWidth(0.15 * mm)
                for wall in geometry.get("walls", ()):
                    if wall.get("floor_id") == zone["floor_id"]:
                        c.line(*point_on_paper((wall["start_x_m"] * 1000, wall["start_y_m"] * 1000)),
                               *point_on_paper((wall["end_x_m"] * 1000, wall["end_y_m"] * 1000)))
                mask = Polygon(region["exterior_mm"], region["holes_mm"])
                font, size = _font(), typo.min_label
                c.setFont(font, size)
                c.setFillGray(0.25)
                for room in geometry.get("rooms", ()):
                    vertices = sorted(room_points.get(room["id"], ()))
                    if room.get("floor_id") != zone["floor_id"] or len(vertices) < 3:
                        continue
                    shape = Polygon([(x, y) for _, x, y in vertices]).intersection(mask)
                    label = room.get("room_code") or room.get("name")
                    if shape.is_empty or not label:
                        continue
                    center = shape.representative_point()
                    half_w = (stringWidth(label, font, size) / 2 + 2) * scale / mm
                    half_h = size * 0.65 * scale / mm
                    if shape.covers(box(center.x-half_w, center.y-half_h, center.x+half_w, center.y+half_h)):
                        x, y = point_on_paper((center.x, center.y))
                        # The open area is hatched, so the code needs its own ground.
                        wide = stringWidth(label, font, size) + 3
                        c.setFillColorRGB(*colors[index % len(colors)])
                        c.rect(x - wide / 2, y - size * 0.55, wide, size * 1.15, stroke=0, fill=1)
                        c.setFillGray(0.25)
                        c.drawCentredString(x, y - size * 0.32, label)
                c.restoreState()

        c.saveState()
        c.setDash(3, 2)
        c.setStrokeGray(0.28)
        c.setLineWidth(0.18 * mm)
        for start, end in eaves:
            c.line(*point_on_paper(start), *point_on_paper(end))
        c.restoreState()

        # Overall dimensions of the footprint stand outside the eaves, with a witness line to each corner.
        p_bl = point_on_paper([min_x, min_y])
        p_br = point_on_paper([max_x, min_y])
        p_tl = point_on_paper([min_x, max_y])
        c.saveState()
        c.setStrokeColorRGB(0.35, 0.40, 0.48)
        c.setFillColorRGB(0.20, 0.25, 0.32)
        c.setLineWidth(0.2 * mm)
        c.setFont(get_pdf_font_name(bold=True), 7.5)
        outer_x, outer_y = point_on_paper([vx, vy])
        dim_x, dim_y = outer_x - 5.5 * mm, outer_y - 5.5 * mm
        c.setLineWidth(0.1 * mm)
        for px in (p_bl[0], p_br[0]):
            c.line(px, p_bl[1] - 1 * mm, px, dim_y - 1.5 * mm)
        for py in (p_bl[1], p_tl[1]):
            c.line(p_bl[0] - 1 * mm, py, dim_x - 1.5 * mm, py)
        c.setLineWidth(0.2 * mm)
        c.line(p_bl[0], dim_y, p_br[0], dim_y)
        c.line(p_bl[0], dim_y - 1.5 * mm, p_bl[0], dim_y + 1.5 * mm)
        c.line(p_br[0], dim_y - 1.5 * mm, p_br[0], dim_y + 1.5 * mm)
        c.drawCentredString((p_bl[0] + p_br[0]) / 2.0, dim_y - 3.2 * mm, f"{(max_x - min_x) / 1000:.2f} m")
        c.line(dim_x, p_bl[1], dim_x, p_tl[1])
        c.line(dim_x - 1.5 * mm, p_bl[1], dim_x + 1.5 * mm, p_bl[1])
        c.line(dim_x - 1.5 * mm, p_tl[1], dim_x + 1.5 * mm, p_tl[1])
        c.translate(dim_x - 2.5 * mm, (p_bl[1] + p_tl[1]) / 2.0)
        c.rotate(90)
        c.drawCentredString(0, 0, f"{(max_y - min_y) / 1000:.2f} m")
        c.restoreState()

        panel_x, panel_y, panel_w, panel_h = panel
        legend_y = draw_go_eng_panel_notes(
            c, panel_x, panel_y + panel_h, panel_w, section_title="STOREY COVERAGE",
            notes=["PRELIMINARY COVERAGE - NOT SOLVED ROOF SURFACES"], typo=typo, min_y=panel_y,
        )
        for index, zone in enumerate(zones):
            y = legend_y - (8 + index * 18) * mm
            if y < panel_y + 8 * mm:
                raise ValueError("A7 storey coverage legend exceeds one sheet")
            c.setFillColorRGB(*colors[index % len(colors)])
            c.rect(panel_x, y - 2 * mm, 5 * mm, 5 * mm, stroke=1, fill=1)
            c.setFillColorRGB(.1, .14, .17)
            c.setFont(_font(bold=True), typo.body)
            c.drawString(panel_x + 9 * mm, y, f"LEVEL {zone['floor_number']}")
            c.setFont(_font(), typo.min_label)
            count = len(zone["regions"])
            c.drawString(panel_x + 9 * mm, y - 6 * mm,
                         f"{zone['area_m2']:.3f} m2  /  {count} {'region' if count == 1 else 'regions'}")
            if uncovered[index].area > 0:
                c.drawString(panel_x + 9 * mm, y - 12 * mm, f"HATCHED: OPEN TO SKY {uncovered[index].area / 1e6:.3f} m2")
        c.setStrokeColorRGB(.19, .22, .25)
        bar_y = bottom + 11 * mm
        c.line(left, bar_y, left + 5000 / scale * mm, bar_y)
        for tick in range(6):
            x = left + tick * 1000 / scale * mm
            c.line(x, bar_y - mm, x, bar_y + mm)
        c.setFont(_font(), typo.min_label)
        c.drawString(left, bottom + 3 * mm, f"5 m  |  SCALE 1:{scale}")
        return scale

    def _draw_sheet_background(
        self, c: pdf_canvas.Canvas, page_size: tuple[float, float]
    ) -> None:
        page_w, page_h = page_size
        inset = SHEET_MARGIN_MM * mm
        c.saveState()
        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.rect(0.0, 0.0, page_w, page_h, fill=1, stroke=0)
        c.setStrokeColor(SLATE_HEADER)
        c.setLineWidth(0.9)
        c.roundRect(
            inset,
            inset,
            page_w - 2 * inset,
            page_h - 2 * inset,
            3.0 * mm,
            fill=0,
            stroke=1,
        )
        c.restoreState()

    def _draw_roof_sheet(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        is_prelim: bool,
        source_status: str,
        geo: GeometryData,
        frame_reports: dict[str, dict[str, Any]],
    ) -> None:
        if any(roof.solved_geometry is not None for roof in geo.roof_planes):
            self._draw_frozen_roof_sheet(c, page_size, input_data, geo, source_status, frame_reports)
            return
        page_w, page_h = page_size
        is_portrait = page_h > page_w
        orient_key = "portrait" if is_portrait else "landscape"
        sheet_tag = "A3P" if is_portrait else "A3L"
        status_text, _, _ = humanize_status_label("preliminary" if is_prelim else source_status)

        # Determine bounding box from roof plane vertices
        all_x: list[float] = []
        all_y: list[float] = []
        for rp in geo.roof_planes:
            for v in rp.boundary_vertices:
                all_x.append(v[0])
                all_y.append(v[1])
        if not all_x:
            all_x = [0.0, 8.0]
            all_y = [0.0, 6.0]
            has_fallback_header = True
        else:
            has_fallback_header = False
        min_x = min(all_x)
        max_x = max(all_x)
        min_y = min(all_y)
        max_y = max(all_y)
        total_w_m = max(max_x - min_x, 1.0)
        total_h_m = max(max_y - min_y, 1.0)

        plan_w_mm, plan_h_mm, _, _ = adaptive_sheet_viewport_mm("A3", orient_key, plan_width_ratio=0.58)
        scale = select_plan_drawing_scale(
            (min_x * MM_PER_M, min_y * MM_PER_M, max_x * MM_PER_M, max_y * MM_PER_M),
            viewport_width_mm=max(plan_w_mm - 12.0, 50.0),
            viewport_height_mm=max(plan_h_mm - 20.0, 50.0),
        )
        left_zone, right_panel, typo = draw_go_eng_hybrid_sheet_chrome(
            c,
            page_w,
            page_h,
            project_name=input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT",
            project_code=input_data.project_code or "-",
            drawing_title_th="ผังหลังคาและแนวระบายน้ำฝน",
            drawing_title_en="ROOF PLAN",
            scale_text=f"1:{scale}",
            sheet_no="A7-01 (1/1)",
            sheet_tag=sheet_tag,
            status_text=status_text,
            short_ref=short_audit_ref(audit_tag),
            plan_width_ratio=0.58,
            show_side_panel=True,
        )
        draw_left, draw_bottom, draw_w, draw_h_full = left_zone
        rp_x, rp_y, rp_w, rp_h = right_panel
        draw_top = draw_go_eng_view_title(
            c, draw_left, draw_bottom + draw_h_full, "ผังหลังคา", "ROOF PLAN", f"1:{scale}", typo
        )
        draw_h = draw_top - draw_bottom

        paper_w_mm = total_w_m * MM_PER_M / scale
        paper_h_mm = total_h_m * MM_PER_M / scale
        origin_x = draw_left + max(0.0, (draw_w - paper_w_mm * mm) / 2.0)
        origin_y = draw_bottom + max(0.0, (draw_h - paper_h_mm * mm) / 2.0)

        roof_rows: list[list[str]] = []
        # ── Draw roof planes ──────────────────────────────────────────────
        for rp in geo.roof_planes:
            verts = rp.boundary_vertices
            if len(verts) < 3:
                continue

            poly_points: list[tuple[float, float]] = []
            for v in verts:
                px = origin_x + ((v[0] - min_x) / total_w_m) * paper_w_mm * mm
                py = origin_y + ((v[1] - min_y) / total_h_m) * paper_h_mm * mm
                poly_points.append((px, py))

            c.setFillColorRGB(0.92, 0.93, 0.94)
            c.setStrokeColorRGB(0.15, 0.15, 0.15)
            c.setLineWidth(0.7)
            p = c.beginPath()
            p.moveTo(poly_points[0][0], poly_points[0][1])
            for pt in poly_points[1:]:
                p.lineTo(pt[0], pt[1])
            p.close()
            c.drawPath(p, fill=1, stroke=1)

            cx = sum(pt[0] for pt in poly_points) / len(poly_points)
            cy = sum(pt[1] for pt in poly_points) / len(poly_points)
            slope_pct = math.tan(math.radians(rp.slope_deg)) * 100
            c.setFont(_font(bold=True), 12.0)
            c.setFillColor(INK_PRIMARY)
            c.drawCentredString(cx, cy + 7.0 * mm, rp.plane_label)
            c.setFont(_font(), 10.5)
            c.drawCentredString(cx, cy, f"Slope {rp.slope_deg:.0f}° ({slope_pct:.0f}%)")
            c.drawCentredString(cx, cy - 6.0 * mm, f"Ridge {rp.ridge_elevation_m:.2f}m / Eave {rp.eave_elevation_m:.2f}m")
            roof_rows.append([rp.plane_label, f"{rp.slope_deg:.0f}°", str(rp.material)])

            self._draw_slope_arrow(
                c, cx, cy + 16.0 * mm, rp.slope_direction_deg, rp.slope_deg
            )
            self._draw_ridge_line(c, poly_points, verts)
            self._draw_eave_line(c, poly_points, verts)

        # ── Downspout markers ─────────────────────────────────────────────
        for rp in geo.roof_planes:
            for ds in rp.downspout_positions:
                dsx = origin_x + ((ds[0] - min_x) / total_w_m) * paper_w_mm * mm
                dsy = origin_y + ((ds[1] - min_y) / total_h_m) * paper_h_mm * mm
                c.setStrokeColorRGB(0.0, 0.4, 0.7)
                c.setFillColorRGB(0.0, 0.4, 0.7)
                c.setLineWidth(0.7)
                c.circle(dsx, dsy, 3.2 * mm, fill=1, stroke=1)
                c.setFont(_font(bold=True), 10.0)
                c.drawString(dsx + 4.0 * mm, dsy - 2.0 * mm, "DP")

        # ── No-data fallback labels for semantic test coverage ────────────
        if has_fallback_header:
            c.setFont(_font(bold=True), 13.0)
            c.setFillColor(INK_PRIMARY)
            c.drawCentredString(draw_left + draw_w / 2.0, draw_bottom + draw_h / 2.0 + 18.0 * mm,
                                "No roof plane data available — reference grid")
            c.setFont(_font(), 10.5)
            c.drawCentredString(draw_left + draw_w / 2.0, draw_bottom + draw_h / 2.0 + 6.0 * mm,
                                "Ridge: ridge lines appear when roof geometry is loaded")
            c.drawCentredString(draw_left + draw_w / 2.0, draw_bottom + draw_h / 2.0 - 4.0 * mm,
                                "Eave: eave drip edges appear when roof geometry is loaded")
            c.drawCentredString(draw_left + draw_w / 2.0, draw_bottom + draw_h / 2.0 - 14.0 * mm,
                                "Metal Roof: roofing material to be specified")

        # ── Right Info Panel (GO-Engineering Extra-Large >= 10.5 pt) ──────
        next_y = rp_y + rp_h
        if roof_rows:
            next_y = draw_go_eng_panel_table(
                c, rp_x, next_y, rp_w,
                section_title="ตารางผืนหลังคา (ROOF SCHEDULE)",
                headers=["ผืน", "ลาดเอียง", "วัสดุ"],
                rows=roof_rows,
                typo=typo,
                col_ratios=[0.28, 0.24, 0.48],
                font_size=typo.min_label,
                min_y=rp_y + 42.0 * mm,
                require_complete=True,
            )
        draw_go_eng_panel_notes(
            c, rp_x, next_y, rp_w,
            section_title="หมายเหตุหลังคา (ROOF NOTES)",
            notes=[
                "ความลาดเอียงแสดงเป็นองศา (% gradient) และหน่วยระยะเป็นเมตร",
                "เส้นประสีแดง = แนวสันหลังคา (Ridge), เส้นสีน้ำเงิน = ชายคา/รางน้ำ (Eave)",
                "โครงสร้างหลังคาและขนาดรางน้ำฝนรอวิศวกรตรวจสอบและลงนามรับรอง",
            ],
            typo=typo,
            font_size=typo.min_label,
            min_y=rp_y + 4.0,
        )

    def _draw_frozen_roof_sheet(
        self, c: pdf_canvas.Canvas, page_size: tuple[float, float],
        input_data: GeneratorInput, geo: GeometryData, source_status: str, frame_reports: dict[str, dict[str, Any]],
    ) -> None:
        """Project immutable millimetre faces without deriving roof quantities."""
        roofs = [
            (roof, validate_frozen_roof_geometry(
                roof.solved_geometry,
                [tuple(value * 1000 for value in point) for point in roof.boundary_vertices],
            ))
            for roof in geo.roof_planes
        ]
        page_w, page_h = page_size
        orientation = "portrait" if page_h > page_w else "landscape"
        status_th, _, _ = humanize_status_label(source_status)
        audit_tag = build_audit_tag(
            input_data.project_code, input_data.spec_version, input_data.design_run_id, input_data.export_id,
        )
        coping_outlines = _parapet_coping_outlines_mm(input_data.spec_json, roofs)
        points = [
            *(point for _, solved in roofs for point in solved["boundary_mm"]),
            *(point for outline in coping_outlines for point in outline),
        ]
        min_x, min_y = min(p[0] for p in points), min(p[1] for p in points)
        max_x, max_y = max(p[0] for p in points), max(p[1] for p in points)
        covering_legend = tuple(dict.fromkeys(
            roof_covering_note(roof.material) for roof, _ in roofs
            if roof_covering_recipe(roof.material) is not None
        ))
        bottom_margin_mm = 24 + 5 * len(covering_legend)
        layouts = [validate_roof_drainage_layout(roof_drainage_layout_source(roof)) for roof, _ in roofs]
        # Keep the vertical leader between the verge and the left grid heads.
        # The upper leader also needs space beyond the top row of bubbles.
        outlet_keys = any(layout is not None and len(layout.outlets) == 6 and model["roof_family"] == "hip"
                          for (_, model), layout in zip(roofs, layouts, strict=True))
        leader_lane_mm = 2.0 if outlet_keys else 0.0
        top_margin_mm = 11.0 if outlet_keys else 5.0
        fits = []
        for plan_ratio in (.56, .70):
            plan_w, plan_h, _, _ = adaptive_sheet_viewport_mm("A3", orientation, plan_width_ratio=plan_ratio)
            fit = next((value for value in PLAN_DRAWING_SCALES
                        if (max_x - min_x) / value <= plan_w - 20 - leader_lane_mm
                        and (max_y - min_y) / value <= plan_h - bottom_margin_mm - top_margin_mm), None)
            if fit is not None:
                fits.append((fit, plan_ratio))
        if not fits:
            raise ValueError("NEEDS_ENGINEER_INPUT: roof overview exceeds supported A3 scales")
        scale, plan_ratio = min(fits)
        composition = input_data.dxf_composition
        plane_properties = {
            str(plane["id"]): plane.get("properties", {})
            for plane in composition.roof.planes
        } if composition is not None and composition.roof is not None else {}
        plan, panel, typo = draw_go_eng_hybrid_sheet_chrome(
            c, page_w, page_h, project_name=input_data.project_name, project_code=input_data.project_code,
            drawing_title_th="ผังหลังคาและแนวระบายน้ำฝน", drawing_title_en="ROOF PLAN & DRAINAGE",
            scale_text=f"1:{scale}", sheet_no="A7", sheet_tag="A3P" if orientation == "portrait" else "A3L",
            status_text=status_th, short_ref=short_audit_ref(audit_tag),
            plan_width_ratio=plan_ratio,
        )
        plan_x, plan_y, plan_w_pt, plan_h_pt = plan
        left, right = plan_x + (12 + leader_lane_mm) * mm, plan_x + plan_w_pt - 8 * mm
        bottom, top = plan_y + bottom_margin_mm * mm, plan_y + plan_h_pt - top_margin_mm * mm
        origin_x = left + ((right-left)-(max_x-min_x)/scale*mm)/2
        origin_y = bottom + ((top-bottom)-(max_y-min_y)/scale*mm)/2

        def project(point: Sequence[float]) -> tuple[float, float]:
            return origin_x+(point[0]-min_x)/scale*mm, origin_y+(point[1]-min_y)/scale*mm

        grid_stations: dict[str, list[float]] = {"X": [], "Y": []}
        shows_grid, shows_walls = _draw_overview_references(
            c, input_data.spec_json, roofs, project, (min_x, min_y, max_x, max_y), typo.min_label,
            grid_stations, leader_lane_mm,
        )

        c.setStrokeColorRGB(0.1, 0.1, 0.1)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        if len(roofs) > 1 and (any(not roof.roof_plane_id for roof,_ in roofs)
                              or len({roof.roof_plane_id for roof,_ in roofs}) != len(roofs)):
            raise ValueError("Roof plan material visibility requires unique owning roof identities")
        visibility = (roof_plan_material_visibility({str(roof.roof_plane_id): solved for roof,solved in roofs})
                      if len(roofs) > 1 else None)
        for (roof, solved), drainage in zip(roofs, layouts, strict=True):
            boundary = [project(point) for point in solved["boundary_mm"]]
            path = c.beginPath()
            path.moveTo(*boundary[0])
            for point in boundary[1:]:
                path.lineTo(*point)
            path.close()
            c.setLineWidth(0.35*mm)
            c.drawPath(path, fill=0, stroke=1)
            for face in solved["faces"]:
                polygon = [project(point) for point in face["vertices_mm"]]
                hatch = make_roof_covering_hatch(
                    [point[:2] for point in face["vertices_mm"]], roof.material,
                    face["fall_direction_xy"], model_per_paper_mm=scale,
                    visible_region=visibility[str(roof.roof_plane_id),str(face["id"])] if visibility is not None else None,
                )
                if hatch is not None:
                    c.saveState()
                    c.setStrokeColorRGB(0.45, 0.45, 0.45)
                    c.setLineWidth(0.13*mm)
                    for start, end in roof_covering_segments(hatch):
                        c.line(*project(start), *project(end))
                    c.restoreState()
                path = c.beginPath()
                path.moveTo(*polygon[0])
                for point in polygon[1:]:
                    path.lineTo(*point)
                path.close()
                c.setLineWidth(0.13*mm)
                c.drawPath(path, fill=0, stroke=1)
                anchor = (sum(p[0] for p in polygon)/len(polygon), sum(p[1] for p in polygon)/len(polygon))
                dx, dy = face["fall_direction_xy"]
                arrow_length = min(solved["plan_dimensions_mm"])/scale*mm*0.12
                if solved["solver_id"] in DECLARED_ROOF_SOLVERS:
                    for start,end in fit_declared_roof_slope_arrow(polygon,(dx,dy),arrow_length,2*mm):
                        c.line(*start,*end)
                else:
                    tip = anchor[0]+dx*arrow_length, anchor[1]+dy*arrow_length
                    c.line(*anchor, *tip)
                    for sign in (-1, 1):
                        c.line(*tip, tip[0]-dx*2*mm+dy*sign*mm, tip[1]-dy*2*mm-dx*sign*mm)
            for key in ("ridges", "hips", "eaves", "verges"):
                c.setLineWidth((0.35 if key == "eaves" else 0.25)*mm)
                for edge in solved[key]:
                    c.line(*project(edge[0]), *project(edge[1]))
            if drainage is not None:
                c.saveState()
                c.setStrokeColorRGB(0, 0, 0)
                for sources, weight in ((drainage.gutters, .25), (drainage.flow_paths, .13)):
                    c.setLineWidth(weight*mm)
                    c.setDash() if weight == .25 else c.setDash(mm, mm)
                    for source in sources:
                        path = c.beginPath()
                        path.moveTo(*project(list(source.points_mm[0])))
                        for point in source.points_mm[1:]:
                            path.lineTo(*project(list(point)))
                        c.drawPath(path, fill=0, stroke=1)
                c.setDash()
                c.setLineWidth(.25*mm)
                falls = {face["id"]: face["fall_direction_xy"] for face in solved["faces"]}
                for outlet in drainage.outlets:
                    px, py = project(list(outlet.position_mm))
                    c.circle(px, py, outlet.diameter_mm/2/scale*mm, fill=0, stroke=1)
                    if len(drainage.outlets) == 6 and solved["roof_family"] == "hip":
                        # Keep the two low outlets at a common corner on different edges.
                        flows = [row for row in drainage.flow_paths if row.outlet_id == outlet.id]
                        if len(flows) != 1 or outlet.id != f"DP-{flows[0].roof_face_id}":
                            continue
                        fx, fy = falls[flows[0].roof_face_id]
                        gutter, = [row for row in drainage.gutters if row.id == outlet.gutter_id]
                        gx, gy = project(list(max(gutter.points_mm, key=lambda pt: math.dist(pt, outlet.position_mm))))
                        span = math.hypot(gx - px, gy - py)
                        label_w = stringWidth(outlet.id, _font(bold=True), typo.min_label) + 2 * mm
                        if span < label_w + 10 * mm:
                            continue
                        ux, uy = (gx - px) / span, (gy - py) / span
                        horizontal = abs(ux) >= abs(uy)
                        stations = grid_stations["X" if horizontal else "Y"]
                        origin, travel = (px, ux) if horizontal else (py, uy)
                        step = 6 * mm + label_w / 2
                        # The grid extends into a concave corner and its head can sit
                        # directly over a short leader. Reserve both ink and bubble.
                        while step + label_w / 2 < span and any(
                            abs(origin + step * travel - pos) < label_w / 2 + 3 * mm for pos in stations
                        ):
                            step += mm
                        if step + label_w / 2 >= span:
                            raise ValueError(f"A7: no clear label station on {gutter.id}")
                        offset = (8 if fy > .9 else 2.6) * mm
                        c.saveState()
                        c.setStrokeColorRGB(.02, .26, .39)
                        c.setFillColorRGB(.02, .26, .39)
                        c.setLineWidth(.22 * mm)
                        elbow_x, elbow_y = px + 5*ux*mm + fx*offset, py + 5*uy*mm + fy*offset
                        c.line(px, py, elbow_x, elbow_y)
                        tail = step - label_w / 2 - 5 * mm
                        c.line(elbow_x, elbow_y, elbow_x + tail*ux, elbow_y + tail*uy)
                        c.translate(px + step*ux + fx*offset, py + step*uy + fy*offset)
                        if not horizontal:
                            c.rotate(90)
                        c.setFont(_font(bold=True), typo.min_label)
                        c.drawCentredString(0, -.30*typo.min_label, outlet.id)
                        c.restoreState()
                c.restoreState()
            xs,ys = zip(*boundary,strict=True)
            lower_left = min(xs),min(ys)
            lower_right = max(xs),min(ys)
            upper_left = min(xs),max(ys)
            c.setLineWidth(0.13*mm)
            c.setFont(_font(bold=True), typo.min_label)
            c.line(lower_left[0], lower_left[1]-8*mm, lower_right[0], lower_right[1]-8*mm)
            for x in (lower_left[0], lower_right[0]):
                c.line(x, lower_left[1]-9*mm, x, lower_left[1]-6*mm)
            c.drawCentredString((lower_left[0]+lower_right[0])/2, lower_left[1]-7*mm,
                                 f"{solved['plan_dimensions_mm'][0]/1000:.2f} m")
            attachment = plane_properties.get(str(roof.roof_plane_id), {}).get("attachment_geometry")
            source_x = [point[0] for point in solved["boundary_mm"]]
            attached_on_right = attachment is not None and (
                float(attachment["exterior_face_x_mm"]) < (min(source_x) + max(source_x)) / 2
            )
            dimension_x = (lower_right[0] + 4 * mm if attached_on_right
                           else lower_left[0] - (8 + leader_lane_mm) * mm)
            c.line(dimension_x, lower_left[1], dimension_x, upper_left[1])
            for y_edge in (lower_left[1], upper_left[1]):
                c.line(dimension_x - mm, y_edge, dimension_x + 2 * mm, y_edge)
            c.saveState()
            c.translate(dimension_x + (1 if attached_on_right else -1) * mm, (lower_left[1]+upper_left[1])/2)
            c.rotate(-90 if attached_on_right else 90)
            c.drawCentredString(0, 0, f"{solved['plan_dimensions_mm'][1]/1000:.2f} m")
            c.restoreState()
        if coping_outlines:
            c.saveState()
            c.setStrokeColorRGB(0.10, 0.28, 0.41)
            c.setFillColorRGB(0.80, 0.86, 0.90)
            c.setLineWidth(0.20 * mm)
            for outline in coping_outlines:
                path = c.beginPath()
                path.moveTo(*project(outline[0]))
                for point in outline[1:]:
                    path.lineTo(*project(point))
                path.close()
                c.drawPath(path, fill=1, stroke=1)
            c.restoreState()
        panel_x, panel_y, panel_w, panel_h = panel
        note_groups: list[tuple[str, ...]] = []
        check_groups: list[tuple[str, ...]] = []
        rain_groups: list[tuple[str, ...]] = []
        rain_column_break = -1
        note_size = typo.min_label
        note_leading = 5.3 * mm

        def width(text: str) -> float:
            return float(stringWidth(text, _font(), note_size))

        def wrap_words(words: list[str], max_width: float) -> tuple[str, ...]:
            lines: list[str] = []
            line = ""
            for word in words:
                if width(word) > max_width:
                    raise ValueError("NEEDS_ENGINEER_INPUT: roof note token exceeds readable sheet width")
                candidate = f"{line} {word}" if line else word
                if line and width(candidate) > max_width:
                    lines.append(line)
                    line = word
                else:
                    line = candidate
            if line:
                lines.append(line)
            return tuple(lines)

        def wrap_notes(texts: list[str], max_width: float) -> list[tuple[str, ...]]:
            groups: list[tuple[str, ...]] = []
            for text in texts:
                words: list[str] = []
                for word in filter(None, text.split(" ")):
                    if "\N{NO-BREAK SPACE}" in word and width(word) > max_width:
                        groups.extend((line,) for line in wrap_words(words, max_width))
                        words = []
                        # Keep a source code together even when its displayed
                        # caption spans several lines in the narrow plan panel.
                        groups.append(wrap_words(word.split("\N{NO-BREAK SPACE}"), max_width))
                    else:
                        words.append(word)
                groups.extend((line,) for line in wrap_words(words, max_width))
            return groups

        reference_notes = []
        if shows_grid:
            reference_notes.append("CHAIN DASH / STRUCTURAL GRID")
        if shows_walls:
            reference_notes.append("GREY DASH / EXTERIOR WALL UNDER ROOF")
        if coping_outlines:
            reference_notes.append("ขอบครอบผนังพาราเพต / PARAPET COPING")
        note_groups.extend(wrap_notes(reference_notes, panel_w - 2 * mm))

        enclosed_house = composition is not None and any(
            shaft.get("properties", {}).get("input_provenance", {}).get("placement_rule") == ENCLOSED_STOREYS_RULE
            for shaft in composition.stair_sources
        )
        if enclosed_house:
            try:
                sanitary_route = build_sanitary_route_model(input_data)
            except SanitaryRouteModelError:
                note_groups.extend(wrap_notes(["SANITARY VENT: ROUTE INPUT REQUIRED"], panel_w - 2 * mm))
            else:
                penetration = sanitary_route.roof_vent
                if penetration is None:
                    for vent in sanitary_route.nodes:
                        if vent.node_type == "vent_to_roof":
                            note_groups.extend(wrap_notes([
                                f"{vent.node_id} / PIPE-LAYOUT / PLAN X {vent.x_m:.3f} m Y {vent.y_m:.3f} m",
                                "VENT ROUTE, FRAMING CLEARANCE AND FLASHING TO BE CHECKED",
                            ], panel_w - 2 * mm))
                elif penetration.get("status") == "PRELIMINARY_INTERSECTION":
                    vx = float(penetration["x_m"])
                    vy = float(penetration["y_m"])
                    px, py = project([vx * 1000, vy * 1000])
                    c.saveState()
                    c.setFillColorRGB(1, 1, 1)
                    c.setStrokeColor(INK_PRIMARY)
                    c.setLineWidth(.18 * mm)
                    c.circle(px, py, 1.3 * mm, stroke=1, fill=1)
                    c.restoreState()
                    note_groups.extend(wrap_notes([
                        f'{penetration["node_id"]} / PIPE-LAYOUT / PLAN X {vx:.3f} m Y {vy:.3f} m',
                        f'PROPOSED VENT AT ROOF FACE {penetration["face_id"]}, EL {penetration["roof_z_m"]:.3f} m',
                        "CONFIRM SLEEVE, FRAMING CLEARANCE, TERMINAL AND FLASHING",
                    ], panel_w - 2 * mm))
                else:
                    note_groups.extend(wrap_notes(["SANITARY VENT: NO COORDINATED ROOF POINT"], panel_w - 2 * mm))
        framing_planes = {
            str(plane["id"]): plane for plane in composition.roof.planes
            if "structure_layout" in plane.get("properties", {})
        } if composition is not None and composition.roof is not None else {}
        from app.services.calculators.roof_fitted_joints import frame_context

        bearing_sources = frame_context(composition) if composition is not None and framing_planes else {}
        for (roof, solved), drainage in zip(roofs, layouts, strict=True):
            slope_deg = solved["inputs"]["slope_deg"]
            gradient = math.tan(math.radians(slope_deg)) * 100
            crest = "RIDGE EL" if solved["ridges"] else "HIGH EL"
            material = str(roof.material).replace("_", " ").upper()
            attachment = plane_properties.get(str(roof.roof_plane_id), {}).get("attachment_geometry")
            levels = f"EAVE EL {solved['eave_elevation_mm']/1000:.3f}m / {crest} {solved['ridge_elevation_mm']/1000:.3f}m"
            notes = [
                f"{roof.plane_label}: {solved['roof_family'].replace('_', ' ').upper()} "
                f"/ SLOPE {slope_deg:g} DEG ({gradient:.1f}%) / MATERIAL {material}",
                f"PLAN AREA {solved['plan_area_m2']:.2f}m2 / ROOF AREA {solved['surface_area_m2']:.2f}m2",
            ]
            if attachment is None:
                notes.append(f"OVERHANG {solved['inputs']['overhang_mm']/1000:.2f}m / {levels}")
            else:
                notes.extend([
                    f"OVERHANG {float(attachment['free_edge_overhang_mm'])/1000:.2f}m FREE EDGES / 0.00m AT WALL",
                    levels,
                ])
            if roof_covering_recipe(roof.material) is None:
                notes.append(roof_covering_note(roof.material))
            # Only name a draft covering from the book frozen on this run.
            # This does not select framing, approve a product or change the BOQ.
            book = input_data.spec_json.get("preliminary_price_book") or {}
            covering_code = {
                "concrete_tile": "ARCH-ROOF-CPAC",
                "metal_sheet": "ARCH-ROOF-MS40",
                "metal_sheet_solar_ready": "ARCH-ROOF-MS40",
            }.get(str(roof.material))
            if covering_code and book.get("status") == "PRELIMINARY":
                rate = (book.get("rates") or {}).get(covering_code) or {}
                if rate.get("code") == covering_code and rate.get("source"):
                    notes.append(f"PRELIMINARY COVERING ONLY / {rate['source']}")
                    notes.append("VERIFY FRAMING AND SOLAR LOADS WITH ENGINEER")
            if drainage is not None:
                notes.append("DRAINAGE PLAN GEOMETRY ONLY; NOT HYDRAULIC APPROVAL")
                notes.extend(f"{outlet.id}: DIA {outlet.diameter_mm:g} mm"
                             for outlet in drainage.outlets)
            checks: list[str] = []
            framing_plane = framing_planes.get(str(roof.roof_plane_id))
            if framing_plane is not None:
                structure = validate_roof_structure_layout(framing_plane)
                if structure is None or structure.roof_geometry_sha256 != solved["geometry_sha256"]:
                    raise ValueError(f"ROOF_STRUCTURE_SOURCE:{roof.roof_plane_id}: stale PDF layout binding")
                bearings = validate_roof_bearings(framing_plane, structure, bearing_sources)
                checks.append(
                    f"FRAMING GEOMETRY: {len(structure.members)} MEMBERS / "
                    f"{len(bearings)} COLUMN-HEAD BEARINGS"
                )
                checks.append("PRELIMINARY FRAMING; ENGINEER REVIEW REQUIRED")
                from app.services.calculators.roof_draft_design import draft_note_lines, read_draft_design

                design = read_draft_design(framing_plane)
                if design:
                    checks.extend(draft_note_lines(design))
                    checks.append("PIT OUTFALL CAPACITY UNVERIFIED / SITE RAINFALL REQUIRED")
                frame_input = framing_plane["properties"].get("frame_analysis")
                from app.services.calculators.roof_connection_welds import (
                    connection_note_lines,
                    has_connection_note_source,
                )

                if has_connection_note_source(frame_input, framing_plane["properties"].get("structure_bearings")):
                    from app.services.calculators.roof_frame_analysis import (
                        validate_roof_frame_analysis,
                    )

                    checks.extend(connection_note_lines(frame_reports.get(str(roof.roof_plane_id))
                                 or validate_roof_frame_analysis(framing_plane, bearing_sources)))
            hydraulics = roof.drainage_hydraulics
            gaps: list[str] = []
            for gap in effective_roof_gap_codes(
                (*roof.gaps, *solved["gaps"]), hydraulics, frame_reports.get(str(roof.roof_plane_id))
            ):
                rate_note = fascia_budget_note(input_data, gap)
                if rate_note:
                    # Keep the provisional evidence visible. The original code remains in the CAD source.
                    gaps.append(f"{rate_note} · VERIFY PRICE / BOQ")
                    continue
                label = humanize_warning(gap, exact=True)
                if (gap == "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT" and hydraulics is not None
                        and hydraulics.conveyance is not None):
                    label = "รางและท่อฝนเป็นแบบร่าง รอทวนฝนท้องถิ่น จุดยึด ทางล้น และกำลังรับน้ำปลายทาง"
                if label != gap:
                    gaps.append(label)
                # Retain the exact visible source phrase used to compare PDF with CAD.
                gaps.append(gap.replace("_", "\N{NO-BREAK SPACE}"))
            if hydraulics is not None:
                if (drainage is None or hydraulics.layout_sha256 != drainage.layout_sha256
                        or hydraulics.roof_geometry_sha256 != solved["geometry_sha256"]
                        or hydraulics.roof_plane_id != roof.roof_plane_id):
                    raise ValueError(f"ROOF_HYDRAULIC_SOURCE:{roof.roof_plane_id}: stale PDF layout binding")
                rating = "OUTLET AND CONVEYANCE RATINGS" if hydraulics.conveyance is not None else "OUTLET RATINGS ONLY"
                capacity_lines = [f"{roof.plane_label}: {rating}", *outlet_capacity_note_lines(hydraulics)]
                if (len(roofs) == 1 and len(drainage.outlets) == 6 and solved["roof_family"] == "hip"
                        and hydraulics.conveyance is not None):
                    checks.append("SEE A7 RAINWATER SCHEDULE / RECEIVERS AND OVERFLOW REQUIRE REVIEW")
                    gutter_grades = hydraulics.conveyance.gutter_grades
                    first_grade = next((i for i, line in enumerate(capacity_lines)
                                        if any(line.startswith(g.gutter_id + " TO ") for g in gutter_grades)), None)
                    rain_width = (page_w - 42 * mm) / 2
                    rain_groups.extend(wrap_notes(capacity_lines[:first_grade], rain_width))
                    if first_grade is not None:
                        rain_column_break = len(rain_groups)
                        rain_groups.extend(wrap_notes(["GRADES / FIXINGS / OVERFLOW / PIPE LEVELS",
                                                       *capacity_lines[first_grade:]], rain_width))
                else:
                    checks.extend(capacity_lines)
            # Framing and its companion checks are compared line by line with A-301.
            # Use the full-width notes sheet for a wide table, keeping the warning
            # on the plan. Drainage-only overviews can wrap in the existing panel.
            if framing_plane is not None and any(width(line) > panel_w - 2 * mm for line in checks):
                warning = "SHORTFALL / " if any("SHORTFALL" in line for line in checks) else ""
                note_groups.extend(wrap_notes([
                    f"{roof.plane_label}: {warning}SEE A7 FRAMING CHECKS",
                    "PRELIMINARY / ENGINEER REVIEW REQUIRED",
                ], panel_w - 2 * mm))
                check_groups.extend(wrap_notes(
                    [f"{roof.plane_label} / FRAMING CHECKS", *checks], page_w - 26 * mm,
                ))
                checks = []
            schedule = [*checks, *gaps, *notes] if hydraulics is not None else [*notes, *checks, *gaps]
            note_groups.extend(wrap_notes(schedule, panel_w - 2 * mm))
        note_lines: list[str] = []
        breakpoints = {0}
        for group in note_groups:
            note_lines.extend(group)
            breakpoints.add(len(note_lines))

        def page_end(start: int, capacity: int) -> int:
            limit = min(start + capacity, len(note_lines))
            return next((end for end in range(limit, start, -1) if end in breakpoints), start)

        c.setFillColor(INK_PRIMARY)
        c.setFont(_font(bold=True), typo.section_heading)
        y = panel_y + panel_h - typo.section_heading
        c.drawString(panel_x, y, "ROOF SCHEDULE & NOTES")
        y -= note_leading * 1.4
        first_page_capacity = max(0, math.floor((y - panel_y - 8 * mm) / note_leading) + 1)
        first_page_count = page_end(0, first_page_capacity)
        # Short framing registers can share the unused end of the scale-bar
        # strip. Preserve whole A-301 rows and reserve the dimension ticks
        # below the lowest eave, even when the plan fills the viewport.
        strip_top = origin_y - 14 * mm
        strip_bottom = plan_y + 2 * mm
        strip_lines = [line for group in check_groups for line in group]
        strip_right = plan_x + plan_w_pt - 2 * mm
        strip_rows = []
        for index, line in enumerate(strip_lines):
            baseline = strip_bottom + (len(strip_lines) - index - 1) * note_leading
            occupied = 5000 / scale * mm + 3 * mm
            for row, legend in enumerate(covering_legend):
                if abs(baseline - (plan_y + (18.5 + 5 * row) * mm)) < note_leading:
                    occupied = max(occupied, width(legend))
            if baseline > strip_top or plan_x + occupied + 5 * mm + width(line) > strip_right:
                break
            strip_rows.append((baseline, line))
        if strip_lines and first_page_count == len(note_lines) and len(strip_rows) == len(strip_lines):
            c.setFont(_font(), note_size)
            for baseline, line in strip_rows:
                c.drawRightString(strip_right, baseline, line)
            check_groups.clear()
        # Wide rows must never flow back into the narrow side panel.
        for group in check_groups:
            note_lines.extend(group)
            breakpoints.add(len(note_lines))
        top, bottom = page_h - 34 * mm, 34 * mm
        capacity = math.floor((top - bottom) / note_leading) + 1
        # For a second roof or a wide register that cannot fit beside the
        # bar, share a short overflow with the plan's text column.
        overflow = len(note_lines) - first_page_count
        if 0 < overflow < capacity // 2:
            target = min(first_page_count, (len(note_lines) + 1) // 2)
            balanced = page_end(0, target)
            if balanced and len(note_lines) - balanced <= capacity:
                first_page_count = balanced
        c.setFont(_font(), note_size)
        for note in note_lines[:first_page_count]:
            c.drawString(panel_x, y, note.replace("\N{NO-BREAK SPACE}", " "))
            y -= note_leading
        if first_page_count < len(note_lines) or rain_groups:
            c.drawString(panel_x, panel_y + 2 * mm, "SOURCE NOTES CONTINUED")

        bar_x, bar_y, segment = plan_x, plan_y + 12 * mm, 1000 / scale * mm
        c.saveState()
        c.setStrokeColor(INK_PRIMARY)
        c.setFillColor(INK_PRIMARY)
        c.setFont(_font(), typo.min_label)
        for row, legend in enumerate(covering_legend):
            c.drawString(plan_x, plan_y + (18.5 + 5 * row) * mm, legend)
        c.setLineWidth(0.35)
        for index in range(5):
            c.rect(bar_x + index * segment, bar_y, segment, 3.2 * mm, fill=1 if index % 2 == 0 else 0, stroke=1)
        c.setFont(_font(bold=True), typo.min_label)
        for index in range(6):
            c.drawCentredString(bar_x + index * segment, bar_y - 5 * mm, str(index))
        c.drawString(bar_x, plan_y + 2 * mm, f"m   SCALE 1:{scale}")
        c.restoreState()

        # Find the register count, then distribute complete note groups across
        # adjacent sheets so the last few notes do not get stranded.
        cuts = [first_page_count]
        while cuts[-1] < len(note_lines):
            stop = page_end(cuts[-1], capacity)
            cuts.append(stop if stop > cuts[-1] else min(cuts[-1] + capacity, len(note_lines)))
        for index in range(len(cuts) - 2, 0, -1):
            left, right = cuts[index - 1], cuts[index + 1]
            choices = [point for point in breakpoints
                       if left < point < right and max(point - left, right - point) <= capacity]
            if choices:
                cuts[index] = min(choices, key=lambda point: (abs(2 * point - left - right), -point))

        # A pair of short registers for separate roofs can share one sheet
        # when every source row still fits at the full 14 pt display size.
        column_width = page_w / 2 - 21 * mm
        registers = [note_lines[start:stop] for start, stop in zip(cuts[:-1], cuts[1:], strict=True)]
        paired = (len(roofs) > 1 and len(registers) == 2
                  and (max(map(len, registers)) - 1) * note_leading * 14.0 / note_size <= top - bottom
                  and all(width(line) * 14.0 / note_size <= column_width
                          for line in note_lines[first_page_count:]))
        for columns in ([registers] if paired else [[register] for register in registers]):
            row_count = max(map(len, columns))
            leading = min((9.2 if paired else 7.6) * mm, (top - bottom) / max(1, row_count - 1))
            widest = max(1.0, max(width(line) for entries in columns for line in entries))
            printable_width = column_width if paired else page_w - 24 * mm
            body_size = min(14.0, note_size * leading / note_leading,
                            note_size * printable_width / widest)
            c.showPage()
            self._draw_sheet_background(c, page_size)
            draw_dated_issue_footer(c, page_w, SHEET_MARGIN_MM * mm, audit_tag)
            c.setFillColor(INK_PRIMARY)
            c.setFont(_font(bold=True), typo.section_heading)
            c.drawString(12 * mm, page_h - 18 * mm, "A7 ROOF SOURCE NOTES - CONTINUATION")
            if paired:
                c.setLineWidth(.15 * mm)
                c.line(page_w / 2, bottom, page_w / 2, top + 3 * mm)
            c.setFont(_font(), max(note_size, body_size))
            for column, entries in enumerate(columns):
                for index, line in enumerate(entries):
                    c.drawString(12 * mm + column * page_w / 2, top - index * leading,
                                 line.replace("\N{NO-BREAK SPACE}", " "))
            c.setFont(_font(), note_size)
            c.drawString(12 * mm, 22 * mm,
                         f"A7 NOTE SHEET {c.getPageNumber()} / NTS / SPEC V{input_data.spec_version} / NOT FOR CONSTRUCTION")
            c.drawString(12 * mm, 16 * mm, f"{short_audit_ref(audit_tag)} / SOURCE: {paper_source_status_label(source_status)}")

        if rain_groups:
            column = 2
            row_index = 0
            for index, group in enumerate(rain_groups):
                if row_index + len(group) > capacity or (index == rain_column_break and column == 0):
                    column += 1
                    row_index = 0
                if column == 2:
                    c.showPage()
                    self._draw_sheet_background(c, page_size)
                    draw_dated_issue_footer(c, page_w, SHEET_MARGIN_MM * mm, audit_tag)
                    c.setFillColor(INK_PRIMARY)
                    c.setFont(_font(bold=True), typo.section_heading)
                    c.drawString(12 * mm, page_h - 18 * mm, "A7 RAINWATER SCHEDULE / PRELIMINARY")
                    c.setLineWidth(.15 * mm)
                    c.line(page_w / 2, bottom, page_w / 2, top + 3 * mm)
                    c.setFont(_font(), note_size)
                    c.drawString(12 * mm, 22 * mm,
                                 f"A7 / NTS / SPEC V{input_data.spec_version} / NOT FOR CONSTRUCTION")
                    c.drawString(12 * mm, 16 * mm, f"{short_audit_ref(audit_tag)} / SOURCE: {paper_source_status_label(source_status)}")
                    column, row_index = 0, 0
                for line in group:
                    c.drawString(12 * mm + column * page_w / 2, top - row_index * note_leading, line)
                    row_index += 1

    def _draw_slope_arrow(
        self,
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        direction_deg: float,
        slope_deg: float,
    ) -> None:
        """Draw a slope direction arrow pointing in the given direction."""
        angle_rad = math.radians(direction_deg)
        arrow_len = 12.0 * mm
        tip_x = x + math.cos(angle_rad) * arrow_len
        tip_y = y + math.sin(angle_rad) * arrow_len

        c.setStrokeColorRGB(0.2, 0.4, 0.2)
        c.setLineWidth(0.6)
        c.line(x, y, tip_x, tip_y)
        # Arrowhead
        head_angle = math.radians(150)
        for sign in (1, -1):
            hx = tip_x + math.cos(angle_rad + sign * head_angle) * arrow_len * 0.3
            hy = tip_y + math.sin(angle_rad + sign * head_angle) * arrow_len * 0.3
            c.line(tip_x, tip_y, hx, hy)

    def _draw_ridge_line(
        self,
        c: pdf_canvas.Canvas,
        poly_points: list[tuple[float, float]],
        verts: list[tuple[float, float, float]],
    ) -> None:
        """Draw ridge (highest z) edge as a dashed line."""
        if len(verts) < 2:
            return
        max_z = max(v[2] for v in verts)
        ridge_indices = [i for i, v in enumerate(verts) if abs(v[2] - max_z) < 0.01]
        if len(ridge_indices) >= 2:
            c.saveState()
            c.setStrokeColorRGB(0.6, 0.2, 0.2)
            c.setLineWidth(0.5)
            c.setDash(4.0 * mm, 2.0 * mm)
            for i in range(len(ridge_indices) - 1):
                idx1 = ridge_indices[i]
                idx2 = ridge_indices[i + 1]
                c.line(
                    poly_points[idx1][0], poly_points[idx1][1],
                    poly_points[idx2][0], poly_points[idx2][1],
                )
            c.restoreState()

    def _draw_eave_line(
        self,
        c: pdf_canvas.Canvas,
        poly_points: list[tuple[float, float]],
        verts: list[tuple[float, float, float]],
    ) -> None:
        """Draw eave (lowest z) edge as a highlighted line."""
        if len(verts) < 2:
            return
        min_z = min(v[2] for v in verts)
        eave_indices = [i for i, v in enumerate(verts) if abs(v[2] - min_z) < 0.01]
        if len(eave_indices) >= 2:
            c.setStrokeColorRGB(0.2, 0.5, 0.8)
            c.setLineWidth(0.8)
            for i in range(len(eave_indices) - 1):
                idx1 = eave_indices[i]
                idx2 = eave_indices[i + 1]
                c.line(
                    poly_points[idx1][0], poly_points[idx1][1],
                    poly_points[idx2][0], poly_points[idx2][1],
                )

    def _draw_source_status_watermark(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        source_status: str,
    ) -> None:
        """Retained as no-op: status is displayed cleanly in IngeTrazo header ribbon."""
        return

    def _draw_title_block(
        self,
        c: pdf_canvas.Canvas,
        page_size: tuple[float, float],
        input_data: GeneratorInput,
        audit_tag: str,
        floor_name: str,
        sheet_index: int,
        sheet_count: int,
        source_status: str = "verified",
    ) -> None:
        page_w, _page_h = page_size
        tb_w = TITLE_BLOCK_WIDTH_MM * mm
        tb_h = TITLE_BLOCK_HEIGHT_MM * mm
        tb_x = page_w - (SHEET_MARGIN_MM * mm) - tb_w
        tb_y = SHEET_MARGIN_MM * mm

        fields = [
            ("ROOF PLAN", _font(bold=True), 10),
            (short_ids(input_data.project_name or input_data.project_code or "SCAFFOLD PROJECT"), _font(), 8),
            (floor_name, _font(), 7),
            (f"SHEET A-01 ({sheet_index}/{sheet_count})", _font(), 7),
            (f"SCALE 1:{DEFAULT_DRAWING_SCALE}", _font(), 7),
            (f"STATUS: {source_status.upper()}", _font(), 6),
            (visible_audit_tag(audit_tag), _font(), 5),
        ]
        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.6)
        c.rect(tb_x, tb_y, tb_w, tb_h, fill=0, stroke=1)
        row_h = tb_h / len(fields)
        for row_idx in range(1, len(fields)):
            y = tb_y + row_idx * row_h
            c.line(tb_x, y, tb_x + tb_w, y)

        for idx, (text, font, size) in enumerate(fields):
            c.setFont(font, size)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.drawString(tb_x + 4.0 * mm, tb_y + tb_h - (idx + 0.68) * row_h, str(text))
