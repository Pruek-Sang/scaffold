"""A2 elevations projected from the same frozen host/floor geometry as CAD."""

from __future__ import annotations

import io
import math
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

from app.services.calculators.stair_access import validate_stair_passage_drawing_sources
from app.services.calculators.vehicle_opening_source import (
    validate_cased_opening_sources,
    validate_vehicle_opening_sources,
)
from app.services.generators.architectural_plan_geometry import (
    ELEVATION_WALL_HEAD_GRAY,
    ELEVATION_WALL_HEAD_LEGEND,
    ElevationFacade,
    ELEVATION_SPAN_LANES,
    elevation_dimension_sources,
    elevation_facades,
    elevation_opening_spans,
    elevation_region_rings,
    elevation_storey_projection,
    elevation_wall_heights,
    wall_geometry,
)
from app.services.generators.base import (
    BaseGenerator,
    DXFFloorInput,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.cad_package_contract import paper_source_status_label
from app.services.generators.document_labels import short_ids
from app.services.generators.drawing_conventions import (
    CONVENTION_VERSION,
    build_audit_tag,
    extract_orientation,
)
from app.services.generators.drawing_orientation import resolve_drawing_orientation
from app.services.generators.elevation_material_sheets import (
    drainage_surfaces,
    draw_material_view,
    facade_surfaces,
    ground_level,
    entry_scene,
    model_scene,
    numbered_openings,
    opening_rows,
    visible_surfaces,
)
from app.services.generators.geometry_loader import validate_frozen_roof_geometry
from app.services.generators.opening_assembly_geometry import (
    GLAZING_GRAY,
    RECESS_GRAY,
    opening_facade_detail,
)
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    BORDER_SUBTLE,
    INK_MUTED,
    INK_PRIMARY,
    INK_SECONDARY,
    SLATE_HEADER,
    STATUS_PRELIM_FG,
    SURFACE_CARD,
    SURFACE_ZEBRA,
    draw_ingetrazo_view_title,
    humanize_status_label,
    fascia_budget_note, humanize_warning,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.roof_drainage_model import plane_roof_gap_codes
from app.services.generators.roof_material_presentation import (
    ParapetSolid,
    frozen_parapet_solids,
    make_roof_covering_hatch,
    project_parapet_elevation,
    roof_covering_recipe,
    roof_covering_segments,
    roof_edge_trim_projection,
    roof_elevation_projection,
)
from app.services.generators.roof_structure_model import (
    ELEVATION_AXIS_GRAY,
    ELEVATION_AXIS_LEGEND,
    Axis2,
    RoofStructureLayout,
    project_roof_member_elevation,
    validate_roof_structure_layout,
)
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as pdf_canvas
from app.services.generators.terrace_projection import elevation_span_policy, entry_elevation, terrace_elevation, terrace_parts, visible_arcs
from shapely.geometry import LineString, MultiPoint, Polygon, box
from shapely.ops import unary_union

_RoofModel = tuple[dict[str, Any], dict[str, Any], RoofStructureLayout | None]


@dataclass(frozen=True)
class _RoofLayer:
    """One roof as seen on one facade, with its edge nearest to the viewer."""

    plane: dict[str, Any]
    edges: list[tuple[tuple[float, float], tuple[float, float]]]
    surfaces: list[dict[str, Any]]
    fascia: list[dict[str, Any]]
    nearness: float

    @property
    def opaque(self) -> Any:
        return unary_union([Polygon(face["polygon"]).buffer(0) for face in [*self.surfaces, *self.fascia]])

    @property
    def silhouette(self) -> Any:
        return MultiPoint([point for edge in self.edges for point in edge]).convex_hull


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


def _roof_models(input_data: GeneratorInput) -> tuple[list[_RoofModel], dict[str, set[str]]]:
    from app.services.calculators.roof_fitted_joints import assessed_roofs

    roof = input_data.dxf_composition.roof if input_data.dxf_composition else None
    if roof is None or not roof.planes:
        return [], {"ROOF_GEOMETRY_MISSING": set()}
    models: list[_RoofModel] = []
    gap_planes: dict[str, set[str]] = {}
    reports = assessed_roofs(input_data.dxf_composition)
    for plane in roof.planes:
        properties = plane.get("properties", {})
        solved = properties.get("solved_geometry")
        if solved is None:
            return [], {"ROOF_SOLVED_GEOMETRY_MISSING": set()}
        solved = validate_frozen_roof_geometry(solved, plane["vertices"])
        models.append((plane, solved, validate_roof_structure_layout(plane)))
        source_gaps = properties.get("gaps", [])
        if not isinstance(source_gaps, (list, tuple)) or any(
            not isinstance(code, str) or not code.strip() for code in source_gaps
        ):
            raise ValueError("Roof source gap codes must be nonempty strings")
        gaps = list(plane_roof_gap_codes(plane, source_gaps, reports.get(str(plane.get("id")))))
        trim = properties.get("edge_trim")
        if trim is None:
            gaps.append("FASCIA_ASSEMBLY_MISSING")
        else:
            from app.services.calculators.roof_geometry import validate_roof_edge_trim
            validate_roof_edge_trim(trim, solved)
            gaps.append("ROOF_EDGE_ASSEMBLY_PRELIMINARY")
        if roof_covering_recipe(str(plane.get("material") or "")) is None:
            gaps.append("ROOF_COVERING_PROFILE_MISSING")
        label = str(plane.get("label") or plane.get("plane_label") or plane.get("id") or "")
        for code in gaps:
            gap_planes.setdefault(code, set()).add(label)
    return models, gap_planes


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
        unframed_ids = (
            validate_stair_passage_drawing_sources(
                source_floors, composition.stair_sources if composition else []
            )
            | validate_vehicle_opening_sources(source_floors)
            | validate_cased_opening_sources(source_floors)
        )
        # Preflight the complete source before starting any page. Legacy flat
        # openings have no host/floor identity and cannot prove an elevation.
        spans = elevation_opening_spans(floors)
        facades = elevation_facades(floors)
        wall_heights = elevation_wall_heights(floors)
        roof_models, gap_planes = _roof_models(input_data)
        gaps = list(gap_planes)
        parapets = frozen_parapet_solids(input_data)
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
        if any(o.get("opening_subtype") == "terrace_open_side" for f in floors for o in f.openings):
            gaps.append("TERRACE_GUARD_REVIEW")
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
        scene = model_scene(input_data) if facades else None
        for index, facade in enumerate(facades, start=1):
            if index > 1:
                canvas.showPage()
            pages.append(self._draw_facade(canvas, input_data, floors, facade, spans,
                                           roof_models, parapets, index, 2 * len(facades), source_status, gaps,
                                           gap_planes, entry_scene(input_data, scene)))
        # One material view for each line elevation, in the same order.
        numbers = numbered_openings(floors)
        material_pages = []
        for index, facade in enumerate(facades, start=len(facades) + 1):
            canvas.showPage()
            material_pages.append(self._draw_materials(
                canvas, input_data, floors, facade, roof_models, parapets, scene, numbers, index,
                2 * len(facades), source_status, gaps, gap_planes))
        if not facades:
            self._sheet_frame(canvas, input_data, "NO ELEVATION", 1, 1, None, source_status, gaps,
                              gap_planes=gap_planes)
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
                                         "pages": pages, "material_pages": material_pages})

    def _draw_materials(self, canvas: pdf_canvas.Canvas, source: GeneratorInput, floors: list[DXFFloorInput],
                        facade: ElevationFacade, roof_models: list[_RoofModel], parapets: list[ParapetSolid],
                        scene: dict[str, Any] | None,
                        numbers: dict[str, tuple[str, str]], index: int, count: int, status: str, gaps: list[str],
                        gap_planes: dict[str, set[str]]) -> dict[str, Any]:
        slabs, _storey_gaps = elevation_storey_projection(facade, elevation_wall_heights(floors))
        toward_viewer = 1. if facade.direction in {"NORTH", "EAST"} else -1.
        roofs = []
        rain = []
        for plane, solved, _structure in roof_models:
            _edges, surfaces = roof_elevation_projection(solved, facade.direction, facade.project)
            trim = plane.get("properties", {}).get("edge_trim")
            fascia = [] if trim is None else roof_edge_trim_projection(trim, solved, facade.direction, facade.project)
            depth = max(toward_viewer * vertex[1 - facade.axis] for face in solved["faces"] for vertex in face["vertices_mm"])
            roofs.append((str(plane.get("label") or "R"), depth, [face["polygon"] for face in surfaces],
                          [face["polygon"] for face in fascia]))
            rain.extend(drainage_surfaces(facade, plane, solved, depth))
        spec = source.spec_json if isinstance(source.spec_json, dict) else {}
        ground = ground_level(scene)
        shown = visible_surfaces([*facade_surfaces(
            facade, floors, slabs, roofs, project_parapet_elevation(parapets, facade.project),
            spec.get("architecture_geometry") or {}, scene), *rain], ground)
        orientation = extract_orientation(source.spec_json)
        composition = source.dxf_composition
        orientation_frame = resolve_drawing_orientation(orientation, composition.site_boundary if composition else None)
        title = f"{facade.title(orientation, orientation_frame=orientation_frame)} · วัสดุและเลขบาน"

        def frame(scale: int, panel: Callable[[tuple[float, float, float, float]], None]) -> None:
            self._sheet_frame(canvas, source, title, index, count, scale, status, gaps, gap_planes=gap_planes, panel=panel)
            self._text(canvas, 306, 88, f"คู่กับรูปเส้น A2 ({index - count // 2} / {count})", 3.2)

        def bubbles(origin_x: float, origin_z: float, low: float, high: float, scale: int) -> None:
            self._draw_elevation_grid_bubbles(canvas, source, facade, origin_x, origin_z, low, high, scale)

        return draw_material_view(
            canvas, source, floors, facade, shown, opening_rows(facade, floors, shown, numbers),
            [(plane, solved) for plane, solved, _structure in roof_models], ground=ground,
            scene=scene, frame=frame, grid_bubbles=bubbles)

    @staticmethod
    def _text(canvas: pdf_canvas.Canvas, x: float, y: float, text: str, size_mm: float = 3.70) -> None:
        canvas.setFont(get_pdf_font_name(), size_mm * mm)
        canvas.setFillColor(INK_PRIMARY)
        canvas.drawString(x * mm, y * mm, text)

    def _sheet_frame(self, canvas: pdf_canvas.Canvas, source: GeneratorInput, title: str,
                     index: int, count: int, scale: int | None, status: str, gaps: list[str],
                     *, gap_planes: dict[str, set[str]], has_wall_heads: bool = False,
                     panel: Callable[[tuple[float, float, float, float]], None] | None = None) -> None:
        page_w, page_h = landscape(A3)
        inset = 10.0 * mm
        bar_h = 6.5 * mm
        bar_y = page_h - inset - bar_h
        status_th, _, _ = humanize_status_label(status)
        audit_tag = build_audit_tag(
            source.project_code, source.spec_version, source.design_run_id, source.export_id
        )

        canvas.saveState()
        # Clean white background + IngeTrazo rounded outer frame
        canvas.setFillColorRGB(1.0, 1.0, 1.0)
        canvas.rect(0, 0, page_w, page_h, fill=1, stroke=0)
        canvas.setStrokeColor(SLATE_HEADER)
        canvas.setLineWidth(0.9)
        canvas.roundRect(inset, inset, page_w - 2 * inset, page_h - 2 * inset, 3.0 * mm, fill=0, stroke=1)

        # Top IngeTrazo header ribbon
        canvas.setFillColor(SURFACE_CARD)
        canvas.rect(inset + 0.5, bar_y, page_w - 2 * inset - 1.0, bar_h - 0.5, fill=1, stroke=0)
        canvas.setStrokeColor(BORDER_SUBTLE)
        canvas.setLineWidth(0.5)
        canvas.line(inset, bar_y, page_w - inset, bar_y)
        canvas.setFont(get_pdf_font_name(bold=True), 9.2)
        canvas.setFillColor(INK_PRIMARY)
        canvas.drawString(inset + 4 * mm, bar_y + 2.0 * mm, f"รูปด้านอาคาร (BUILDING ELEVATIONS)  |  {title}")
        canvas.setFont(get_pdf_font_name(), 8.0)
        canvas.setFillColor(STATUS_PRELIM_FG)
        canvas.drawRightString(page_w - inset - 4 * mm, bar_y + 2.0 * mm, f"สถานะ: {status_th}")

        # Bottom horizontal divider above Notes + Title Block band
        canvas.setStrokeColor(BORDER_SUBTLE)
        canvas.setLineWidth(0.55)
        canvas.line(inset, 82 * mm, page_w - inset, 82 * mm)

        # IngeTrazo View Title centered neatly above divider line
        scale_str = f"1:{scale}" if scale else "N/A"
        draw_ingetrazo_view_title(
            canvas,
            page_w / 2.0,
            88.0 * mm,
            f"รูปด้านอาคาร · {title}",
            "BUILDING ELEVATION",
            scale_str,
        )

        # Left notes card, with paper-sized text and an explicit reference for additional source findings.
        card_x, card_y, card_w, card_h = 14 * mm, 14 * mm, 246 * mm, 64 * mm
        canvas.setFillColor(SURFACE_ZEBRA)
        canvas.setStrokeColor(BORDER_SUBTLE)
        canvas.setLineWidth(0.5)
        canvas.roundRect(card_x, card_y, card_w, card_h, 2.0 * mm, fill=1, stroke=1)
        if panel is not None:
            panel((card_x, card_y, card_w, card_h))
        else:
            self._notes(canvas, source, (card_x, card_y, card_w, card_h), gaps, gap_planes, has_wall_heads)

        # Compact IngeTrazo 6-row Title Block at bottom-right (x = 266..406 mm, y = 14..78 mm)
        tb_x, tb_y, tb_w, tb_h = 266 * mm, 14 * mm, 140 * mm, 64 * mm
        canvas.setFillColorRGB(1.0, 1.0, 1.0)
        canvas.setStrokeColor(SLATE_HEADER)
        canvas.setLineWidth(0.8)
        canvas.roundRect(tb_x, tb_y, tb_w, tb_h, 2.0 * mm, fill=1, stroke=1)
        label_col_w = 34.0 * mm
        tb_rows = [
            ("โครงการ / PROJECT", short_ids(source.project_name or source.project_code or "SCAFFOLD")),
            ("แบบแสดง / DRAWING", f"รูปด้าน · {title}"),
            ("แผ่นที่ / SHEET", f"A2 ({index} / {count})"),
            ("มาตราส่วน / SCALE", f"SCALE 1:{scale}" if scale else "SCALE N/A"),
            ("รุ่นแบบ / SPEC", f"SPEC VERSION {source.spec_version}"),
            ("สถานะ / STATUS", paper_source_status_label(status)),
        ]
        row_h = tb_h / len(tb_rows)
        canvas.setStrokeColor(BORDER_SUBTLE)
        canvas.setLineWidth(0.5)
        canvas.line(tb_x + label_col_w, tb_y, tb_x + label_col_w, tb_y + tb_h)
        for idx, (lbl, val) in enumerate(tb_rows):
            ry_top = tb_y + tb_h - idx * row_h
            ry_bot = ry_top - row_h
            if idx > 0:
                canvas.setStrokeColor(BORDER_SUBTLE)
                canvas.setLineWidth(0.45)
                canvas.line(tb_x, ry_top, tb_x + tb_w, ry_top)
            canvas.setFillColor(SURFACE_ZEBRA)
            canvas.rect(tb_x + 0.5, ry_bot + 0.4, label_col_w - 0.8, row_h - 0.8, fill=1, stroke=0)
            canvas.setFont(get_pdf_font_name(bold=True), 7.8)
            canvas.setFillColor(INK_SECONDARY)
            canvas.drawString(tb_x + 2.2 * mm, ry_bot + row_h * 0.34, lbl)
            value_font = get_pdf_font_name(bold=(idx in (0, 1, 2)))
            canvas.setFont(value_font, 8.3)
            canvas.setFillColor(INK_PRIMARY if idx != 5 else STATUS_PRELIM_FG)
            disp_val, room = val, tb_w - label_col_w - 4.5 * mm
            while len(disp_val) > 2 and canvas.stringWidth(disp_val, value_font, 8.3) > room:
                disp_val = disp_val[:-2] + "…"
            canvas.drawString(tb_x + label_col_w + 2.5 * mm, ry_bot + row_h * 0.34, disp_val)

        # Discreet bottom-left footer outside border
        canvas.setFont(get_pdf_font_name(), 7.5)
        canvas.setFillColor(INK_MUTED)
        canvas.drawString(
            inset,
            5.5 * mm,
            f"จัดทำโดย SCAFFOLD (แบบเบื้องต้น รอสถาปนิก/วิศวกรผู้มีใบอนุญาตตรวจสอบและลงนาม) · {short_audit_ref(audit_tag)}",
        )
        canvas.restoreState()

    @staticmethod
    def _notes(canvas: pdf_canvas.Canvas, source: GeneratorInput, card: tuple[float, float, float, float],
               gaps: list[str], gap_planes: dict[str, set[str]], has_wall_heads: bool) -> None:
        card_x, card_y, card_w, card_h = card
        canvas.setFont(get_pdf_font_name(bold=True), 11.5)
        canvas.setFillColor(ACCENT_NAVY)
        canvas.drawString(card_x + 3.5 * mm, card_y + card_h - 5.5 * mm, "หมายเหตุรูปด้านและรายการตรวจสอบ (Elevation Notes & Review Items)")

        left = [
            "NOT FOR CONSTRUCTION · แบบเบื้องต้น รอสถาปนิก/วิศวกรผู้มีใบอนุญาตตรวจสอบและลงนาม (Preliminary)",
            "มิติผนังและช่องเปิด (Wall and opening dimensions): mm · ค่าระดับพื้น (FFL): m · TRACE: source-linked",
        ]
        gap_labels = {
            "TERRACE_GUARD_REVIEW": "ขอบระเบียงเปิด รอตรวจราวกันตก จุดยึด และทางระบายน้ำ",
            "ROOF_GEOMETRY_MISSING": "หลังคา: รอข้อมูลเรขาคณิตหลังคา (Roof geometry missing)",
            "ROOF_SOLVED_GEOMETRY_MISSING": "หลังคา: รอการคำนวณระนาบหลังคา (Roof faces unresolved)",
            "FROZEN_FACADE_SOURCE_MISSING": "รูปด้าน: ยังไม่มีข้อมูลผนัง/ช่องเปิด/ระดับพื้นต้นทาง",
            "FACADE_COVERAGE_INCOMPLETE": "รูปด้าน: ข้อมูลรูปด้านยังไม่ครบ 4 ทิศทาง",
            "OPENING_ASSEMBLY_MISSING": "ประตู-หน้าต่าง: รอยืนยันรายละเอียดวงกบและบานเปิด (Opening assembly)",
            "ROOF_COVERING_PROFILE_MISSING": "วัสดุมุงหลังคา: รอระบุรูปแบบแผ่นมุงหลังคา (Roof covering profile)",
            "FASCIA_ASSEMBLY_MISSING": "เชิงชาย: รอระบุขนาดและรายละเอียดหน้าตัดเชิงชาย (Fascia assembly)",
            "ROOF_EDGE_ASSEMBLY_PRELIMINARY": "เชิงชายและฝ้าชายคา: ข้อมูลเบื้องต้น รอยืนยันการยึดและรายการ BOQ (Fascia preliminary)",
            "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT": "โครงสร้างหลังคา: รอวิศวกรคำนวณและลงนามรับรอง (Roof structure needs engineer input)",
            "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT": "รอวิศวกรยืนยันราง ท่อฝนและจุดระบายปลายทาง (Roof drainage needs engineer input)",
            "ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT": "กรอบหลังคาและจุดรับน้ำหนัก: รอวิศวกรตรวจสอบ (Roof footprint/support)",
            "SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT": "ฝ้าชายคา: รอกำหนดรายละเอียดวัสดุฝ้าและโครงคร่าว (Soffit assembly)",
        }
        # Merge matching translations only after collecting their source planes.
        notes: dict[str, set[str]] = {}
        for gap in sorted(set(gaps)):
            if gap.startswith(("OPENING_HOST_MISSING:", "FLOOR_SLAB_", "STOREY_JUNCTION_")):
                continue
            note_txt = fascia_budget_note(source, gap) or gap_labels.get(gap) or humanize_warning(gap)
            if note_txt:
                notes.setdefault(note_txt, set()).update(gap_planes.get(gap, ()))
        for note_txt, owners in notes.items():
            planes = ", ".join(sorted(filter(None, owners)))
            left.append(f"[{planes}] {note_txt}" if planes else note_txt)
        if any(gap.startswith("FLOOR_SLAB_SOURCE_MISSING:") for gap in gaps):
            left.append("พื้น ค.ส.ล.: รอข้อมูลความหนาแผ่นพื้น (Slab source missing)")
        if any(gap.startswith("FLOOR_SLAB_OUTLINE_MISSING:") for gap in gaps):
            left.append("พื้น ค.ส.ล.: รอยืนยันขอบเขตพื้น (Slab outline missing)")
        if any(gap.startswith("STOREY_JUNCTION_UNRESOLVED:") for gap in gaps):
            left.append("รอยต่อระหว่างชั้น: รอตรวจสอบรายละเอียดผนังชนท้องพื้น (Storey junction unresolved)")
        missing_hosts = sum(gap.startswith("OPENING_HOST_MISSING:") for gap in set(gaps))
        if missing_hosts:
            left.append(f"ช่องเปิดที่ยังไม่ผูกผนังรับน้ำหนัก: {missing_hosts} รายการ (ดูรายละเอียดใน Manifest)")
        if has_wall_heads:
            left.append(ELEVATION_WALL_HEAD_LEGEND)

        note_font = get_pdf_font_name()
        note_size_pt = 10.5
        note_size_mm = note_size_pt / mm
        line_step = 5.2 * mm
        column_padding = 3.5 * mm
        first_y = card_y + card_h - 11 * mm
        capacity = int((first_y - card_y - 4 * mm) / line_step) + 1
        note_blocks = [_wrapped(f"• {text}", 236.0, note_size_mm) for text in left]
        if sum(map(len, note_blocks)) <= capacity:
            columns = [note_blocks]
            column_pitch = card_w
        else:
            column_pitch = card_w / 2
            narrow_width = (column_pitch - column_padding * 2) / mm
            columns = [[], []]
            remaining = [capacity, capacity]
            column = 0
            for note_index, text in enumerate(left):
                lines = _wrapped(f"• {text}", narrow_width, note_size_mm)
                if len(lines) > remaining[column] and column == 0:
                    column = 1
                reserve = int(note_index < len(left) - 1 and column == 1)
                if len(lines) + reserve > remaining[column]:
                    columns[column].append([f"• ดูรายการตรวจสอบเพิ่มเติมในชุด CAD ({len(left) - note_index})"])
                    break
                columns[column].append(lines)
                remaining[column] -= len(lines)

        canvas.setFont(note_font, note_size_pt)
        canvas.setFillColor(INK_PRIMARY)
        for column, blocks in enumerate(columns):
            row = 0
            for lines in blocks:
                for line in lines:
                    canvas.drawString(card_x + column_padding + column * column_pitch,
                                      first_y - row * line_step, line)
                    row += 1

    def _draw_facade(self, canvas: pdf_canvas.Canvas, source: GeneratorInput, floors: list[DXFFloorInput],
                     facade: ElevationFacade, spans: dict[str, Any],
                     roof_models: list[_RoofModel], parapets: list[ParapetSolid],
                     index: int, count: int, status: str, gaps: list[str],
                     gap_planes: dict[str, set[str]], entry: dict[str, Any] | None = None) -> dict[str, Any]:
        walls = []
        for floor, wall in facade.walls:
            start, end, *_ = wall_geometry(wall)
            left, right = sorted((facade.project(start), facade.project(end)))
            walls.append((left, floor.level_z_mm, right, floor.level_z_mm + float(wall["height_mm"])))
        slabs, _storey_gaps = elevation_storey_projection(facade, elevation_wall_heights(floors))
        roof: list[tuple[float, float, float, float]] = []
        roof_layers: list[_RoofLayer] = []
        fascia_faces = []
        member_axes: list[Axis2] = []
        depth_axis = 1 - facade.axis
        toward_viewer = 1. if facade.direction in {"NORTH", "EAST"} else -1.
        for plane, solved, structure in roof_models:
            edges, surfaces = roof_elevation_projection(solved, facade.direction, facade.project)
            roof.extend((a[0], a[1], b[0], b[1]) for a, b in edges)
            trim = plane.get("properties", {}).get("edge_trim")
            faces = ([] if trim is None
                     else roof_edge_trim_projection(trim, solved, facade.direction, facade.project))
            fascia_faces.extend(faces)
            roof_layers.append(_RoofLayer(plane, edges, surfaces, faces, max(
                toward_viewer * vertex[depth_axis] for face in solved["faces"] for vertex in face["vertices_mm"])))
            if structure is not None:
                member_axes.extend(axis for member in structure.members
                    if (axis := project_roof_member_elevation(member, facade.project)) is not None)
        screen = project_parapet_elevation(parapets, facade.project)
        head_bounds = [region.bounds for region in facade.wall_head_regions.values()]
        xs = [0., facade.width_mm, *[v for edge in roof for v in (edge[0], edge[2])],
              *[v for bounds in head_bounds for v in (bounds[0], bounds[2])],
              *[x for axis in member_axes for x, _ in axis],
              *[value for _, patch in screen for value in (patch.bounds[0], patch.bounds[2])]]
        zs = [0., *[p[1] for face in fascia_faces for p in face["polygon"]],
              *[v for bounds in head_bounds for v in (bounds[1], bounds[3])],
              *[v for slab in slabs for v in (slab.bounds[1], slab.bounds[3])],
              *[v for wall in walls for v in (wall[1], wall[3])],
              *[v for edge in roof for v in (edge[1], edge[3])],
              *[z for axis in member_axes for _, z in axis],
              *[value for _, patch in screen for value in (patch.bounds[1], patch.bounds[3])]]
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
                          index, count, scale, status, gaps, gap_planes=gap_planes,
                          has_wall_heads=bool(head_bounds))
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
        def draw_mask(region: Any) -> None:
            """Cover the ink of everything farther from the viewer than this surface."""
            canvas.saveState()
            canvas.setFillGray(1)
            draw_region(region, fill=True)
            canvas.restoreState()

        drawn_edges: set[tuple[tuple[float, float], ...]] = set()

        def draw_roof(layer: _RoofLayer) -> None:
            draw_mask(layer.opaque)
            canvas.saveState()
            canvas.setStrokeGray(.05)
            canvas.setLineWidth(.35 * mm)
            for (ax, az), (bx, bz) in layer.edges:
                key = tuple(sorted(((round(ax, 6), round(az, 6)), (round(bx, 6), round(bz, 6)))))
                if key in drawn_edges or math.hypot(bx - ax, bz - az) <= 1e-6:
                    continue
                drawn_edges.add(key)
                canvas.line((origin_x + ax / scale) * mm, (origin_z + az / scale) * mm,
                            (origin_x + bx / scale) * mm, (origin_z + bz / scale) * mm)
            canvas.setLineWidth(.13 * mm)
            canvas.setStrokeGray(140 / 255)
            for surface in layer.surfaces:
                hatch = make_roof_covering_hatch(surface["polygon"], str(layer.plane.get("material") or ""),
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
            canvas.setStrokeGray(38 / 255)
            canvas.setLineWidth(.25 * mm)
            for face in layer.fascia:
                path = canvas.beginPath()
                first, *rest = face["polygon"]
                path.moveTo((origin_x+first[0]/scale)*mm, (origin_z+first[1]/scale)*mm)
                for x, z in rest:
                    path.lineTo((origin_x+x/scale)*mm, (origin_z+z/scale)*mm)
                path.close()
                canvas.drawPath(path, stroke=1, fill=0)
            canvas.restoreState()

        # Paint from far to near, so a roof behind the house stays behind its
        # walls and the eaves cover the wall heads they hide from this side.
        front_roofs = []
        for layer in sorted(roof_layers, key=lambda row: row.nearness):
            nearer_walls = [region for _floor, wall in facade.walls
                            if min(toward_viewer * point[depth_axis] for point in wall_geometry(wall)[:2])
                            > layer.nearness + 1.
                            and (region := facade.wall_regions[str(wall["id"])]).intersects(layer.silhouette)]
            if not nearer_walls:
                front_roofs.append(layer)
                continue
            draw_roof(layer)
            draw_mask(unary_union(nearer_walls))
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
                circular = opening.get("opening_subtype") == "fixed_circular_infill"
                if circular:
                    # Keep the documented rectangular rough opening as a light
                    # construction line. The solid ink belongs to the round frame.
                    canvas.saveState()
                    canvas.setStrokeGray(.68)
                    canvas.setLineWidth(.11 * mm)
                    canvas.setDash(1.2 * mm, .9 * mm)
                draw_region(aperture)
                detail = opening_facade_detail(opening, (left, bottom, right, top))
                if detail is not None:
                    canvas.saveState()
                    canvas.setLineWidth((.10 if circular else .18) * mm)
                    for _marker, (x0, z0, x1, z1) in detail.contours:
                        draw_region(box(x0, z0, x1, z1).intersection(visible_host))
                    canvas.setDash()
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
                if circular:
                    canvas.restoreState()
                    radius = min(right - left, top - bottom) / 2
                    cx = (origin_x + (left + right) / (2 * scale)) * mm
                    cy = (origin_z + (bottom + top) / (2 * scale)) * mm
                    canvas.saveState()
                    canvas.setStrokeGray(.15)
                    radii = [(radius, .35)]
                    if detail is not None:
                        radii.append((radius - float(detail.profile["frame_face_mm"]), .18))
                    for r, weight in radii:
                        if r <= 0:
                            continue
                        canvas.setLineWidth(weight * mm)
                        size = r * mm / scale
                        for arc_from, arc_to in visible_arcs((left + right) / 2, (bottom + top) / 2, r, visible_host):
                            if (arc_from, arc_to) == (0., 360.):
                                canvas.circle(cx, cy, size, stroke=1, fill=0)
                            else:
                                canvas.arc(cx-size, cy-size, cx+size, cy+size, arc_from, arc_to-arc_from)
                    canvas.restoreState()
                inventory.append({"opening_id": opening_id, "floor_id": str(floor.floor_id),
                                  "host_wall_id": str(opening["host_wall_segment_id"])})
        canvas.saveState()
        for guard, region in terrace_elevation(terrace_parts(source.spec_json), facade):
            canvas.setStrokeGray(.45 if guard.style == "glass" else .20)
            canvas.setLineWidth((.13 if guard.style == "glass" else .25) * mm)
            draw_region(region)
        steps = list(entry_elevation(entry, facade))
        canvas.setStrokeGray(.20)
        canvas.setLineWidth(.25 * mm)
        for _code, _key, region in steps:
            draw_region(region)
        canvas.restoreState()
        for layer in front_roofs:
            draw_roof(layer)
        canvas.setLineWidth(.25 * mm)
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
        if screen:
            canvas.saveState()
            # Opaque foreground surfaces cover the correctly located roof behind them.
            canvas.setStrokeGray(.29)
            canvas.setLineWidth(.25*mm)
            for part, patch in screen:
                canvas.setFillGray(.90 if part == "wall" else .54)
                draw_region(patch, fill=True)
                for ring, _ in elevation_region_rings(patch):
                    for (ax, az), (bx, bz) in zip(ring, [*ring[1:], ring[0]], strict=True):
                        if (ax, az) != (bx, bz):
                            canvas.line((origin_x+ax/scale)*mm, (origin_z+az/scale)*mm,
                                        (origin_x+bx/scale)*mm, (origin_z+bz/scale)*mm)
            canvas.restoreState()
        for floor in floors:
            y = origin_z + floor.level_z_mm / scale
            floor_end = origin_x + facade.width_mm / scale
            canvas.setLineWidth(.13 * mm)
            canvas.line(origin_x * mm, y * mm, (floor_end + 4) * mm, y * mm)
            # Crisp architectural datum triangle marker (P4-02)
            canvas.saveState()
            tri = canvas.beginPath()
            tri.moveTo((floor_end + 3.2) * mm, y * mm)
            tri.lineTo((floor_end + 1.8) * mm, (y + 2.0) * mm)
            tri.lineTo((floor_end + 4.6) * mm, (y + 2.0) * mm)
            tri.close()
            canvas.setFillGray(0.20)
            canvas.drawPath(tri, fill=1, stroke=0)
            canvas.restoreState()
            self._text(canvas, floor_end + 6, y + 1, f"FFL L{floor.floor_number} {floor.level_z_mm / 1000:+.3f} m")
        if floors:
            # Ground line and earth hatch at the site datum (0.11 mm gray; preserves CAD strokes). A raised
            # floor keeps its overall dimension at the same height, so its ground shows on both sides only.
            lowest = min(fl.level_z_mm for fl in floors)
            wall_end = origin_x + facade.width_mm / scale
            g_y = (origin_z + min(lowest, ground_level(entry)) / scale) * mm
            stretches = ([(origin_x - 4.0, wall_end + 4.0)] if lowest <= 0
                         else [(origin_x - 22.0, origin_x - 5.0), (wall_end + 5.0, wall_end + 22.0)])
            canvas.saveState()
            canvas.setStrokeGray(0.45)
            canvas.setLineWidth(0.11 * mm)
            for start_mm, end_mm in stretches:
                gx0, gx1 = start_mm * mm, end_mm * mm
                canvas.line(gx0, g_y, gx1, g_y)
                cur_gx = gx0 + 2.0 * mm
                while cur_gx < gx1 - 1.5 * mm:
                    canvas.line(cur_gx, g_y, cur_gx - 1.8 * mm, g_y - 2.0 * mm)
                    cur_gx += 3.2 * mm
            canvas.restoreState()
            if lowest > 0:
                self._text(canvas, wall_end + 24.0, origin_z - 1.0, "GL +0.000 m", 3.2)
        # Subtle structural grid bubbles along projected facade axis (0.11 mm slate dash + circle,
        # distinct from CAD contour/dimension/roof strokes and >= 2.5 mm text height).
        self._draw_elevation_grid_bubbles(canvas, source, facade, origin_x, origin_z, min_z, max_z, scale)
        # Roof ridge datum when roof geometry extends above highest finished floor.
        if roof and floors and max_z > max(fl.level_z_mm for fl in floors) + 100.0:
            ridge_y = origin_z + max_z / scale
            # The roof may overhang the wall, so the label starts beyond whichever reaches further.
            floor_end = origin_x + max(facade.width_mm, *(x for ax, _, bx, _ in roof for x in (ax, bx))) / scale
            canvas.saveState()
            canvas.setStrokeColorRGB(0.45, 0.52, 0.62)
            canvas.setLineWidth(0.11 * mm)
            canvas.setDash([3.0, 2.0])
            canvas.line(origin_x * mm, ridge_y * mm, (floor_end + 4.0) * mm, ridge_y * mm)
            canvas.setDash()
            canvas.restoreState()
            self._text(canvas, floor_end + 6.0, ridge_y - 1.0, f"RIDGE {max_z / 1000:+.3f} m", size_mm=3.20)
        dimension_sources = elevation_dimension_sources(floors, facade)
        span_lane = float(ELEVATION_SPAN_LANES[elevation_span_policy(
            steps, min((floor.level_z_mm for floor in floors), default=0.0), facade.width_mm)])
        canvas.saveState()
        canvas.setStrokeGray(.05)
        canvas.setFillGray(.05)
        canvas.setLineWidth(.13*mm)
        canvas.setFont(get_pdf_font_name(), 3.70*mm)
        for source_dimension in dimension_sources:
            first, second = source_dimension.first, source_dimension.second
            a = (origin_x+first[0]/scale, origin_z+first[1]/scale)
            b = (origin_x+second[0]/scale, origin_z+second[1]/scale)
            horizontal = source_dimension.kind == "wall_span"
            shift = (0., -span_lane) if horizontal else (-16. if source_dimension.kind == "wall_height" else -8., 0.)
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
            canvas.drawCentredString(0, 1.75*mm, f"{source_dimension.value_mm:.0f}")
            canvas.restoreState()
        canvas.restoreState()
        canvas.setLineWidth(.18 * mm)
        bar_x, bar_y, bar_w = 20., 89., 5000 / scale
        canvas.line(bar_x * mm, bar_y * mm, (bar_x + bar_w) * mm, bar_y * mm)
        for tick in range(6):
            x = bar_x + 1000 * tick / scale
            canvas.line(x * mm, (bar_y - 1) * mm, x * mm, (bar_y + 1) * mm)
        self._text(canvas, bar_x + bar_w + 4, bar_y - 1, f"5 m / 1:{scale}")
        self._text(canvas, 306, 88, f"วัสดุ เลขบาน ระยะ ดู A2 ({index + count // 2} / {count})", 3.2)
        return {"direction": facade.direction, "scale_denominator": scale,
                "opening_inventory": inventory,
                "dimension_inventory": [row.proof_entry() for row in dimension_sources],
                **({"entry_stairs": [code for code, _key, _region in steps]} if steps else {})}

    @staticmethod
    def _draw_elevation_grid_bubbles(
        canvas: pdf_canvas.Canvas,
        source: GeneratorInput,
        facade: ElevationFacade,
        origin_x: float,
        origin_z: float,
        min_z: float,
        max_z: float,
        scale: int,
    ) -> None:
        """Project structural grid lines and bubbles cleanly above the elevation silhouette."""
        spec = source.spec_json if isinstance(source.spec_json, dict) else {}
        anc = (spec.get("architecture_geometry") or {}).get("ancillary_geometry") or {}
        raw_grids = anc.get("structural_grids_v2") or anc.get("structural_grids") or []
        if not raw_grids:
            return
        expected_dir = "X" if facade.axis == 0 else "Y"
        r_bub = 3.0 * mm
        # Place bubble center above roof peak, staying inside A3 viewport header (y <= 274 mm)
        by_mm = min(268.0, origin_z + max_z / scale + 9.0)
        line_bot_mm = max(96.0, origin_z + min_z / scale - 2.0)
        by = by_mm * mm
        line_top = by - r_bub
        line_bot = line_bot_mm * mm
        if line_top <= line_bot:
            return
        font_b = get_pdf_font_name(bold=True)
        canvas.saveState()
        for grid in raw_grids:
            direction = str(grid.get("axis_direction") or "").upper()
            label = str(grid.get("axis_label") or "").strip()
            pos_m = grid.get("position_m")
            if direction != expected_dir or not label or pos_m is None:
                continue
            pos_mm = float(pos_m) * 1000.0
            proj_mm = facade.project((pos_mm, pos_mm))
            if proj_mm < -500.0 or proj_mm > facade.width_mm + 500.0:
                continue
            gx = (origin_x + proj_mm / scale) * mm
            if gx < 18.0 * mm or gx > 395.0 * mm:
                continue
            canvas.setStrokeColorRGB(0.45, 0.52, 0.62)
            canvas.setLineWidth(0.11 * mm)
            canvas.setDash([3.5, 2.0, 0.8, 2.0])
            canvas.line(gx, line_bot, gx, line_top)
            canvas.setDash()
            canvas.setFillColorRGB(1.0, 1.0, 1.0)
            canvas.setStrokeColor(ACCENT_NAVY)
            canvas.setLineWidth(0.55)
            canvas.circle(gx, by, r_bub, fill=1, stroke=1)
            # Keep numeric grid tags distinct from standalone dimension numerals (r"\d+")
            # so CAD-PDF elevation dimension ink proofs never confuse grid bubbles with dims.
            bubble_text = f"G{label}" if label.isdigit() else label[:3]
            canvas.setFillColor(ACCENT_NAVY)
            canvas.setFont(font_b, 7.5)
            canvas.drawCentredString(gx, by - 2.4, bubble_text[:3])
        canvas.restoreState()
