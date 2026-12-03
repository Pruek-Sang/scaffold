"""Plot canonical section entities as searchable A6 PDF vector pages."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
import io
from typing import Any

from ezdxf import bbox
from ezdxf.entities.boundary_paths import PolylinePath
from ezdxf.enums import TextEntityAlignment
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import getAscentDescent, stringWidth
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.base import DXFCompositionInput, GeneratorInput
from app.services.generators.drawing_conventions import APPID_SCAFFOLD, PLAN_DRAWING_SCALES
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.roof_structure_model import SECTION_AXIS_MARKER


Point2 = tuple[float, float]
_PLOT = (22., 82., 398., 260.)


def _tags(entity: Any) -> set[str]:
    if not entity.has_xdata(APPID_SCAFFOLD):
        return set()
    return {str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD) if tag.code == 1000}


@dataclass(frozen=True)
class _Label:
    text: str
    font: str
    paper_height_mm: float
    start: Point2
    bounds: tuple[float, float, float, float]


def _label(entity: Any, scale: int) -> _Label:
    align, at, _ = entity.get_placement()
    if align not in {TextEntityAlignment.LEFT, TextEntityAlignment.CENTER, TextEntityAlignment.BOTTOM_RIGHT}:
        raise ValueError(f"A6: unsupported section label alignment {align}")
    if entity.dxf.get("rotation", 0.) != 0.:
        raise ValueError("A6: unsupported rotated section label")
    text = str(entity.dxf.text)
    font = get_pdf_font_name(bold="SECTION_TITLE" in _tags(entity))
    height = max(2.5, float(entity.dxf.height)/scale)
    width_mm = stringWidth(text, font, height*mm)/mm
    ascent, descent = (value/mm*scale for value in getAscentDescent(font, height*mm))
    x, y = float(at.x), float(at.y)
    if align == TextEntityAlignment.CENTER:
        x -= width_mm*scale/2
    elif align == TextEntityAlignment.BOTTOM_RIGHT:
        x -= width_mm*scale
        y -= descent
    return _Label(text, font, height, (x, y), (x, y+descent, x+width_mm*scale, y+ascent))


def _fit(entities: Sequence[Any]) -> tuple[int, Point2, list[_Label]]:
    from app.services.generators.dxf_section_elevation_views import fit_section_gap_notes

    geometry = [entity for entity in entities if entity.dxftype() != "TEXT"]
    extents = bbox.extents(geometry, fast=False)
    if not extents.has_data:
        raise ValueError("A6: section has no plot geometry")
    x0, y0, x1, y1 = _PLOT
    for scale in PLAN_DRAWING_SCALES:
        fit_section_gap_notes(entities, float(scale))
        labels = [_label(entity, scale) for entity in entities if entity.dxftype() == "TEXT"]
        left = min([extents.extmin.x, *(label.bounds[0] for label in labels)])
        bottom = min([extents.extmin.y, *(label.bounds[1] for label in labels)])
        right = max([extents.extmax.x, *(label.bounds[2] for label in labels)])
        top = max([extents.extmax.y, *(label.bounds[3] for label in labels)])
        if (right-left)/scale <= x1-x0-4 and (top-bottom)/scale <= y1-y0-4:
            return scale, ((x0+x1)/2-(left+right)/2/scale, (y0+y1)/2-(bottom+top)/2/scale), labels
    raise ValueError("A6: measured section does not fit the supported paper scales")


def _outline(canvas: pdf_canvas.Canvas, rings: Sequence[Sequence[Point2]], *,
             project: Callable[[float, float], Point2], close: bool, fill: bool) -> None:
    path = canvas.beginPath()
    for first, *rest in rings:
        path.moveTo(*project(*first))
        for point in rest:
            path.lineTo(*project(*point))
        if close:
            path.close()
    canvas.drawPath(path, fill=int(fill), stroke=int(not fill), fillMode=0)


def _draw(canvas: pdf_canvas.Canvas, entities: Sequence[Any], labels: list[_Label],
          scale: int, origin: Point2) -> None:
    def project(x: float, y: float) -> Point2:
        return (origin[0]+x/scale)*mm, (origin[1]+y/scale)*mm

    # The canonical emitter has a controlled entity inventory. Unsupported
    # geometry fails rather than being silently discarded or approximated.
    for entity in sorted(entities, key=lambda row: row.dxftype() != "HATCH"):
        kind = entity.dxftype()
        markers = _tags(entity)
        if kind == "TEXT":
            continue
        canvas.saveState()
        canvas.setStrokeGray(.08)
        canvas.setLineWidth(.25*mm)
        if "SECTION_GROUND" in markers:
            canvas.setStrokeGray(.32)
            canvas.setLineWidth(.18*mm)
        if "SECTION_LEVEL" in markers:
            canvas.setStrokeGray(.48)
            canvas.setLineWidth(.13*mm)
        if "SECTION_ROOF_PROFILE" in markers:
            canvas.setStrokeGray(.12)
        if "SECTION_WALL_HEAD" in markers:
            canvas.setStrokeGray(.34)
            canvas.setLineWidth(.18*mm)
        if SECTION_AXIS_MARKER in markers:
            canvas.setStrokeGray(.18)
            canvas.setFillGray(.18)
            canvas.setLineWidth(.13*mm)
            canvas.setDash(2*mm, mm)
        if kind == "LINE":
            start, end = entity.dxf.start, entity.dxf.end
            canvas.line(*project(start.x, start.y), *project(end.x, end.y))
        elif kind == "LWPOLYLINE":
            if entity.has_arc or entity.dxf.get("const_width", 0.) != 0.:
                raise ValueError("A6: unsupported curved or wide section polyline")
            _outline(canvas, [list(entity.get_points("xy"))], project=project, close=entity.closed, fill=False)
        elif kind == "HATCH":
            if not entity.dxf.solid_fill or any(not isinstance(path, PolylinePath) for path in entity.paths):
                raise ValueError("A6: unsupported section hatch pattern or boundary")
            if any(any(bulge for _, _, bulge in path.vertices) for path in entity.paths):
                raise ValueError("A6: unsupported curved section patch")
            canvas.setFillGray(.87)
            _outline(canvas, [[(x,y) for x,y,_ in path.vertices] for path in entity.paths],
                     project=project, close=True, fill=True)
        elif kind == "POINT" and SECTION_AXIS_MARKER in markers:
            point = entity.dxf.location
            canvas.circle(*project(point.x, point.y), .35*mm, stroke=0, fill=1)
        else:
            raise ValueError(f"A6: unsupported section entity {kind}")
        canvas.restoreState()
    canvas.setFillGray(.06)
    for label in labels:
        canvas.setFont(label.font, label.paper_height_mm*mm)
        canvas.drawString(*project(*label.start), label.text)


def draw_canonical_section_pdf(
    source: GeneratorInput, composition: DXFCompositionInput, audit_tag: str,
) -> tuple[bytes, list[dict[str, Any]], str]:
    from app.services.generators.dxf_generator import CompositeAssembler
    from app.services.generators.dxf_section_elevation_views import draw_section_views
    from app.services.calculators.roof_fitted_joints import assessed_roofs

    assembler = CompositeAssembler()
    views = draw_section_views(assembler.msp, composition.floors, composition.roof, composition.footings,
        composition.section_lines, offset_x=0., offset_y=0., audit_tag=audit_tag,
        stair_shafts=composition.stair_sources, frame_reports=assessed_roofs(composition))
    if len(views) != len(composition.section_lines) or len({v.layout_name for v in views}) != len(views):
        raise ValueError("A6: incomplete or duplicate canonical section cuts")

    buffer = io.BytesIO()
    canvas = pdf_canvas.Canvas(buffer, pagesize=landscape(A3))
    canvas.setTitle(f"Building Sections - {source.project_code}")
    canvas.setAuthor("SCAFFOLD")
    canvas.setSubject(f"SCAFFOLD {audit_tag}")
    sections = []
    overall_status = "preliminary"
    for index, view in enumerate(views, 1):
        if index > 1:
            canvas.showPage()
        entities = [row for row in assembler.msp if f"sheet_layout={view.layout_name}" in _tags(row)]
        gaps = sorted({tag for row in entities for tag in _tags(row) if "_GAP" in tag and "=" not in tag})
        status = "needs_engineer_input" if gaps or view.source_status == "needs_data" else "preliminary"
        if status == "needs_engineer_input":
            overall_status = status
        scale, origin, labels = _fit(entities)
        canvas.setStrokeGray(.35)
        canvas.setLineWidth(.18*mm)
        canvas.rect(10*mm, 10*mm, 400*mm, 277*mm)
        canvas.line(10*mm, 66*mm, 410*mm, 66*mm)
        canvas.setFillGray(.06)
        canvas.setFont(get_pdf_font_name(bold=True), 3.5*mm)
        canvas.drawString(20*mm, 271*mm, "BUILDING SECTIONS")
        _draw(canvas, entities, labels, scale, origin)
        canvas.setFont(get_pdf_font_name(), 2.5*mm)
        canvas.drawString(20*mm, 52*mm, "PRELIMINARY - NOT FOR CONSTRUCTION")
        canvas.drawString(20*mm, 45*mm, "SOURCE: CANONICAL FINITE SECTION / SEE MANIFEST")
        canvas.drawString(20*mm, 38*mm, f"STATUS: {status.upper().replace('_', ' ')}")
        if any(row.dxftype() == "LINE" and "SECTION_GROUND" in _tags(row) for row in entities):
            canvas.drawString(20*mm, 31*mm, "Ground line follows the section datum")
        canvas.drawString(220*mm, 31*mm, "CAD source mm / section levels m")
        if any("SECTION_WALL_HEAD" in _tags(row) for row in entities):
            canvas.drawString(220*mm, 24*mm, "Wall head joints: nonbearing / engineer review pending")
        canvas.drawString(220*mm, 52*mm, f"A6 / {view.drawing_title} / {index} OF {len(views)}")
        canvas.drawString(220*mm, 45*mm, f"SCALE 1:{scale} / SPEC V{source.spec_version}")
        canvas.drawString(220*mm, 38*mm, f"RUN {source.design_run_id.hex[:8].upper()}")
        canvas.line(20*mm, 22*mm, (20+5000/scale)*mm, 22*mm)
        for step in range(6):
            x = (20+step*1000/scale)*mm
            canvas.line(x, 21*mm, x, 23*mm)
        canvas.drawString(20*mm, 16*mm, "5 m scale bar")
        sections.append({"layout_name": view.layout_name, "scale": scale, "source_status": status, "gaps": gaps})
    canvas.save()
    return finalize_archival_pdf(buffer.getvalue()), sections, overall_status
