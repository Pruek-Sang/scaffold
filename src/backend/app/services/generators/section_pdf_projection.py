"""Plot canonical section entities as searchable A6 PDF vector pages."""
from __future__ import annotations

import io
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Any

from app.services.generators.base import DXFCompositionInput, GeneratorInput
from app.services.generators.document_labels import short_ids
from app.services.generators.drawing_conventions import (
    APPID_SCAFFOLD,
    PLAN_DRAWING_SCALES,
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
    humanize_direction,
    humanize_status_label,
    fascia_budget_note, humanize_warning,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.roof_structure_model import SECTION_AXIS_MARKER
from app.services.generators.section_foundations import fit_footing_labels
from ezdxf import bbox
from ezdxf.entities.boundary_paths import PolylinePath
from ezdxf.enums import TextEntityAlignment
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import getAscentDescent, stringWidth
from reportlab.pdfgen import canvas as pdf_canvas

Point2 = tuple[float, float]
_PLOT = (22., 82., 398., 266.)
CAPITAL_RATIO = .73  # Capital height of the sheet font for a text size of 1.
_SOURCE_NOTE_MARKERS = {
    "SECTION_ROOF_SOURCE_GAP", "SECTION_STAIR_COORDINATION_GAP",
    "SECTION_OPENING_ASSEMBLY_GAP",
}


def _tags(entity: Any) -> set[str]:
    if not entity.has_xdata(APPID_SCAFFOLD):
        return set()
    return {str(tag.value) for tag in entity.get_xdata(APPID_SCAFFOLD) if tag.code == 1000}


_VIEW_LAYERS = {"Grid": "แนวกริด", "Dimensions": "เส้นมิติ", "Levels": "ระดับพื้น"}


def _layer(markers: set[str]) -> str | None:
    if "SECTION_GRID" in markers:
        return "Grid"
    if markers & {"SECTION_DIMENSION", "SECTION_DIMENSION_TICK", "SECTION_DIMENSION_LABEL"}:
        return "Dimensions"
    if "SECTION_LEVEL" in markers:
        return "Levels"
    return None


@dataclass(frozen=True)
class _Label:
    text: str
    font: str
    paper_height_mm: float
    start: Point2
    bounds: tuple[float, float, float, float]
    layer: str | None


def _humanize_section_text(raw: str) -> str:
    """Clean raw direction tokens (`looking_north`) and ALL-CAPS gap codes while preserving section IDs & levels."""
    text = str(raw or "")
    for token in ("looking_north", "looking_south", "looking_east", "looking_west"):
        if token in text.lower().replace(" ", "_"):
            text = text.replace(token.replace("_", " "), humanize_direction(token))
            text = text.replace(token, humanize_direction(token)).replace(
                token.upper(), humanize_direction(token)
            )
    stripped = text.strip()
    if "_" in stripped and stripped.replace("_", "").replace(":", "").replace(" ", "").isupper():
        return humanize_warning(stripped)
    # Humanize verbose internal ALL-CAPS engineering gap notes while keeping section titles, levels & scale intact
    if (
        len(stripped) >= 20
        and stripped.isupper()
        and any(kw in stripped for kw in ("MISSING", "UNVERIFIED", "NOT ", "PENDING", "GAP", "PRELIMINARY", "NEEDS "))
        and not stripped.startswith(("SECTION ", "SCALE ", "FFL ", "LEVEL "))
    ):
        return humanize_warning(stripped)
    return text


def _paper_height(entity: Any, scale: int) -> float:
    return max(3.70, float(entity.dxf.height)/scale)


def _printed_size(size_mm: float, text: str) -> tuple[float, float]:
    """Width and capital height of a plain text in model mm."""
    return stringWidth(text, get_pdf_font_name(), size_mm), CAPITAL_RATIO*size_mm


def _label(entity: Any, scale: int) -> _Label:
    align, at, _ = entity.get_placement()
    if align not in {TextEntityAlignment.LEFT, TextEntityAlignment.CENTER, TextEntityAlignment.BOTTOM_RIGHT}:
        raise ValueError(f"A6: unsupported section label alignment {align}")
    if entity.dxf.get("rotation", 0.) != 0.:
        raise ValueError("A6: unsupported rotated section label")
    markers = _tags(entity)
    raw_text = str(entity.dxf.text)
    text = _humanize_section_text(raw_text)
    font = get_pdf_font_name(bold="SECTION_TITLE" in markers)
    height = _paper_height(entity, scale)
    width_mm = stringWidth(text, font, height*mm)/mm
    ascent, descent = (value/mm*scale for value in getAscentDescent(font, height*mm))
    x, y = float(at.x), float(at.y)
    if align == TextEntityAlignment.CENTER:
        x -= width_mm*scale/2
    elif align == TextEntityAlignment.BOTTOM_RIGHT:
        x -= width_mm*scale
        y -= descent
    return _Label(text, font, height, (x, y), (x, y+descent, x+width_mm*scale, y+ascent), _layer(markers))


def _fit(
    entities: Sequence[Any], plot: tuple[float, float, float, float],
) -> tuple[int, Point2, list[_Label]]:
    from app.services.generators.dxf_section_elevation_views import (
        fit_section_gap_notes,
    )

    geometry = [entity for entity in entities if entity.dxftype() != "TEXT"]
    extents = bbox.extents(geometry, fast=False)
    if not extents.has_data:
        raise ValueError("A6: section has no plot geometry")
    x0, y0, x1, y1 = plot
    codes = [entity for entity in entities if "SECTION_FOOTING_LABEL" in _tags(entity)]
    for scale in PLAN_DRAWING_SCALES:
        fit_section_gap_notes(entities, float(scale))
        # The codes share one text size, so one measure serves all of them.
        size = max((_paper_height(row, scale) for row in codes), default=3.70)*scale
        fit_footing_labels(entities, partial(_printed_size, size))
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

    earth_marker = ("SECTION_OUTSIDE_GROUND" if any("SECTION_OUTSIDE_GROUND" in _tags(row) for row in entities)
                    else "SECTION_GROUND")
    # The canonical emitter has a controlled entity inventory. Unsupported
    # geometry fails rather than being silently discarded or approximated.
    for entity in sorted(entities, key=lambda row: row.dxftype() != "HATCH"):
        kind = entity.dxftype()
        markers = _tags(entity)
        if kind == "TEXT":
            continue
        layer = _layer(markers)
        if layer:
            canvas.addLiteral(f"/OC /{layer} BDC")
        canvas.saveState()
        canvas.setStrokeGray(.08)
        canvas.setLineWidth(.25*mm)
        if "SECTION_GROUND" in markers:
            canvas.setStrokeGray(.32)
            canvas.setLineWidth(.18*mm)
        if "SECTION_OUTSIDE_GROUND" in markers:
            canvas.setStrokeGray(.2)
            canvas.setLineWidth(.3*mm)
        if "SECTION_LEVEL" in markers:
            canvas.setStrokeGray(.48)
            canvas.setLineWidth(.13*mm)
        if "SECTION_GRID" in markers:
            canvas.setStrokeGray(.38)
            canvas.setLineWidth(.13*mm)
            if kind == "LINE":
                canvas.setDash(2*mm, mm)
        if markers & {"SECTION_DIMENSION", "SECTION_DIMENSION_TICK"}:
            canvas.setStrokeGray(.45)
            canvas.setLineWidth(.13*mm)
        if "SECTION_ROOF_PROFILE" in markers:
            canvas.setStrokeGray(.12)
        if "SECTION_CEILING_FINISH" in markers:
            canvas.setStrokeGray(.39)
            canvas.setLineWidth(.18*mm)
        if "SECTION_STAIR_SURFACE" in markers:
            canvas.setStrokeColor(ACCENT_NAVY)
            canvas.setLineWidth(.38 * mm)
        if "SECTION_TERRACE_GUARD" in markers:
            canvas.setLineWidth((.13 if "part=glass" in markers else .25) * mm)
        if "SECTION_BEAM" in markers:
            canvas.setLineWidth(.35 * mm)
        if markers & {"SECTION_PEDESTAL", "SECTION_PILE"}:
            canvas.setLineWidth(.18 * mm)
            if "projection_status=projected" in markers:
                canvas.setDash(1.2 * mm, .8 * mm)
        if "SECTION_PARAPET" in markers:
            canvas.setStrokeGray(.29)
            canvas.setLineWidth(.25*mm)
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
            p0 = project(start.x, start.y)
            p1 = project(end.x, end.y)
            canvas.line(*p0, *p1)
            # Architectural ground-earth diagonal hatch beneath the outside ground, or the datum without one (P4-02)
            if earth_marker in markers and abs(p1[0] - p0[0]) > 8.0 * mm:
                canvas.saveState()
                canvas.setStrokeGray(0.55)
                canvas.setLineWidth(0.12 * mm)
                gx0, gx1 = min(p0[0], p1[0]), max(p0[0], p1[0])
                gy = p0[1]
                step_h = 3.2 * mm
                cur_x = gx0 + 1.5 * mm
                while cur_x < gx1 - 1.5 * mm:
                    canvas.line(cur_x, gy, cur_x - 2.0 * mm, gy - 2.2 * mm)
                    cur_x += step_h
                canvas.restoreState()
            # Crisp elevation datum triangle marker on SECTION_LEVEL reference lines (P4-02)
            elif ("SECTION_ROOF_CUT_LEVEL" in markers
                  or ("SECTION_LEVEL" in markers and abs(p1[0] - p0[0]) > 10.0 * mm)):
                canvas.saveState()
                lx_m = min(p0[0], p1[0]) + 1.5 * mm
                ly_m = p0[1]
                tri = canvas.beginPath()
                tri.moveTo(lx_m, ly_m)
                tri.lineTo(lx_m - 1.6 * mm, ly_m + 2.2 * mm)
                tri.lineTo(lx_m + 1.6 * mm, ly_m + 2.2 * mm)
                tri.close()
                canvas.setFillGray(0.22)
                canvas.setStrokeGray(0.22)
                canvas.drawPath(tri, fill=1, stroke=0)
                canvas.restoreState()
        elif kind == "CIRCLE" and "SECTION_GRID" in markers:
            centre = entity.dxf.center
            canvas.circle(*project(centre.x, centre.y), max(2.30, float(entity.dxf.radius) / scale) * mm,
                          stroke=1, fill=0)
        elif kind == "LWPOLYLINE":
            if entity.has_arc or entity.dxf.get("const_width", 0.) != 0.:
                raise ValueError("A6: unsupported curved or wide section polyline")
            _outline(canvas, [list(entity.get_points("xy"))], project=project, close=entity.closed, fill=False)
        elif kind == "HATCH":
            if not entity.dxf.solid_fill or any(not isinstance(path, PolylinePath) for path in entity.paths):
                raise ValueError("A6: unsupported section hatch pattern or boundary")
            if any(any(bulge for _, _, bulge in path.vertices) for path in entity.paths):
                raise ValueError("A6: unsupported curved section patch")
            if "SECTION_PARAPET" in markers:
                canvas.setFillGray(.54 if "part=coping" in markers else .90)
            elif "SECTION_STAIR_BODY" in markers:
                canvas.setFillGray(.94 if "body_part=tread_cap" in markers else .76)
            else:
                canvas.setFillGray(.80 if "SECTION_BEAM_POCHE" in markers else .87)
            _outline(canvas, [[(x,y) for x,y,_ in path.vertices] for path in entity.paths],
                     project=project, close=True, fill=True)
        elif kind == "POINT" and SECTION_AXIS_MARKER in markers:
            point = entity.dxf.location
            canvas.circle(*project(point.x, point.y), .35*mm, stroke=0, fill=1)
        else:
            raise ValueError(f"A6: unsupported section entity {kind}")
        canvas.restoreState()
        if layer:
            canvas.addLiteral("EMC")
    canvas.setFillGray(.06)
    for label in labels:
        if label.layer:
            canvas.addLiteral(f"/OC /{label.layer} BDC")
        canvas.setFont(label.font, label.paper_height_mm*mm)
        canvas.drawString(*project(*label.start), label.text)
        if label.layer:
            canvas.addLiteral("EMC")


def _receiver_notes(source: GeneratorInput) -> list[str]:
    """Copy demand and independent rating status from the same verified roof as the drawing."""
    from app.services.calculators.roof_draft_drainage import draft_pipe_sizes
    from app.services.calculators.roof_drainage_draft import read_eave_hydraulic_evidence

    geometry = source.spec_json.get("architecture_geometry") or {}
    checks = read_eave_hydraulic_evidence(geometry)
    if not checks:
        return []
    if str(geometry.get("design_run_id")) != str(source.design_run_id):
        raise ValueError("A6: drainage source belongs to another run")
    lines = []
    for plane in geometry["ancillary_geometry"]["roof_planes"]:
        report = checks.get(plane["id"]) or {}
        schedule = report.get("receiver_schedule") or []
        if not schedule:
            continue
        sizes = sorted(set(draft_pipe_sizes(plane["properties"]).values()))
        pipe = "PVC " + ", ".join(f"DN{d:g}" for d in sizes) if sizes else "pipe size unverified"
        lines.append(f"{plane['plane_label']} / {pipe} / required L/min / rating")
        for row in sorted(schedule, key=lambda r: r["receiver_ref"]):
            rating = row["status"]
            if row["capacity_lpm"] is not None:
                rating += f" {row['capacity_lpm']:g}"
            lines.append(f"{row['receiver_ref']}   {row['required_lpm']:.3f}   {rating}")
    return lines


def draw_canonical_section_pdf(
    source: GeneratorInput, composition: DXFCompositionInput, audit_tag: str,
) -> tuple[bytes, list[dict[str, Any]], str]:
    from app.services.calculators.roof_fitted_joints import assessed_roofs
    from app.services.generators.dxf_generator import CompositeAssembler
    from app.services.generators.dxf_section_elevation_views import (
        draw_section_views,
        section_framing_sources,
        section_grid_sources,
    )
    from app.services.generators.elevation_material_sheets import ground_level
    from app.services.generators.floor_plan_pdf_generator import compile_plan_scene
    from app.services.generators.roof_material_presentation import frozen_parapet_solids
    from app.services.generators.section_dimensions import section_dimension_grids
    from app.services.generators.section_foundations import section_foundation_sources
    from app.services.generators.stair_presentation import section_stair_body_sources
    from app.services.generators.terrace_projection import terrace_parts

    scene = compile_plan_scene(source)
    outside_ground = None if scene is None else ground_level(scene)
    assembler = CompositeAssembler()
    views = draw_section_views(assembler.msp, composition.floors, composition.roof, composition.footings,
        composition.section_lines, offset_x=0., offset_y=0., audit_tag=audit_tag,
        stair_shafts=composition.stair_sources, frame_reports=assessed_roofs(composition),
        beam_sources=section_framing_sources(source.spec_json),
        outside_ground_mm=outside_ground,
        stair_body_sources=section_stair_body_sources(source),
        grid_sources=section_grid_sources(source.spec_json),
        foundation_sources=section_foundation_sources(source.spec_json),
        dimension_grids=section_dimension_grids(source.spec_json),
        parapet_solids=frozen_parapet_solids(source), guards=terrace_parts(source.spec_json))
    if len(views) != len(composition.section_lines) or len({v.layout_name for v in views}) != len(views):
        raise ValueError("A6: incomplete or duplicate canonical section cuts")

    buffer = io.BytesIO()
    canvas = pdf_canvas.Canvas(buffer, pagesize=landscape(A3))
    canvas.setTitle(f"Building Sections - {source.project_code}")
    canvas.setAuthor("SCAFFOLD")
    canvas.setSubject(f"SCAFFOLD {audit_tag}")
    sections = []
    overall_status = "preliminary"
    receiver_notes = _receiver_notes(source)
    plane_labels = {
        str(plane.get("id", plane.get("label", "roof"))):
            str(plane.get("label") or plane.get("plane_label") or plane.get("id") or "roof")
        for plane in composition.roof.planes
    } if composition.roof else {}
    for index, view in enumerate(views, 1):
        if index > 1:
            canvas.showPage()
        entities = [row for row in assembler.msp if f"sheet_layout={view.layout_name}" in _tags(row)]
        gaps = sorted({tag for row in entities for tag in _tags(row) if "_GAP" in tag and "=" not in tag})
        status = "needs_engineer_input" if gaps or view.source_status == "needs_data" else "preliminary"
        if status == "needs_engineer_input":
            overall_status = status
        source_notes_list: list[str] = []
        roof_notes: dict[str, set[str]] = {}
        for row in entities:
            tags = _tags(row)
            if row.dxftype() != "TEXT" or not _SOURCE_NOTE_MARKERS.intersection(tags):
                continue
            raw = str(row.dxf.text)
            if "SECTION_ROOF_SOURCE_GAP" in tags:
                # Keep the A6 disclosure and translation tied to the source code,
                # independent of the more compact plane-specific CAD wording.
                if any(tag.startswith("draft_sha256=") for tag in tags):
                    code, = (tag.split("=", 1)[1] for tag in tags if tag.startswith("gap_code="))
                    raw = code.replace("_", " ")
                plane_id, = (tag.split("=", 1)[1] for tag in tags if tag.startswith("roof_plane_id="))
                rate_note = fascia_budget_note(source, raw)
                # Preserve both forms for every unresolved source item.
                display_notes = (
                    (f"{rate_note} · VERIFY PRICE / BOQ",) if rate_note else (humanize_warning(raw, exact=True), raw)
                )
                for note in display_notes:
                    roof_notes.setdefault(note, set()).add(plane_labels[plane_id])
            else:
                source_notes_list.append(raw)
        if "SECTION_STAIR_COORDINATION_GAP" in gaps and source.spec_json.get("hip_stair_clearance") is not None:
            from app.services.hip_preliminary import read_stair_clearance

            stair = read_stair_clearance(source.spec_json, source.design_run_id)
            if stair and stair["lowest"]:
                source_notes_list.extend([
                    f"Stair headroom {stair['measured_mm']:.1f} mm / {stair['status']}",
                    f"{stair['lowest']['surface_id']} / {stair['lowest']['kind']} / min. {stair['minimum_mm']:g} mm",
                    f"Roof frame allowance {stair['frame_reservation_mm']:g} mm / services excluded",
                ])
        # Only the current cut supplies gap owners. Separate headings keep the
        # complete translated and canonical strings at their original line widths.
        groups: dict[tuple[str, ...], list[str]] = {}
        for note, owners in roof_notes.items():
            groups.setdefault(tuple(sorted(owners)), []).append(note)
        source_notes = list(dict.fromkeys(source_notes_list))
        headings: set[str] = set()
        for planes, notes in groups.items():
            heading = f"หลังคา / ROOF · {', '.join(planes)}"
            headings.add(heading)
            source_notes.extend([heading, *notes])
        if receiver_notes:
            # The hydraulic register covers the whole building, including planes
            # outside this cut. Keep it distinct from cut-specific review items.
            heading = "จุดรับน้ำทั้งอาคาร / ALL RECEIVERS"
            headings.add(heading)
            source_notes.extend([heading, *receiver_notes])
        drawing_entities = [
            row for row in entities
            if row.dxftype() != "TEXT" or not _SOURCE_NOTE_MARKERS.intersection(_tags(row))
        ]
        note_font = get_pdf_font_name()
        heading_font = get_pdf_font_name(bold=True)
        note_size = 10.5
        note_panel_width = max(
            86.0, max((stringWidth(note, heading_font if note in headings else note_font, note_size)
                       / mm + 8.0 for note in source_notes), default=0.0),
        )
        note_panel_x = _PLOT[2] - note_panel_width
        plot = (_PLOT[0], _PLOT[1], note_panel_x - 8.0, _PLOT[3]) if source_notes else _PLOT
        scale, origin, labels = _fit(drawing_entities, plot)
        page_w, page_h = landscape(A3)
        inset = 10.0 * mm
        bar_h = 6.5 * mm
        bar_y = page_h - inset - bar_h
        status_th, _, _ = humanize_status_label(status)
        title_clean = _humanize_section_text(view.drawing_title)

        canvas.saveState()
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
        canvas.drawString(inset + 4 * mm, bar_y + 2.0 * mm, f"รูปตัดอาคาร (BUILDING SECTIONS)  |  {title_clean}")
        canvas.setFont(get_pdf_font_name(), 8.0)
        canvas.setFillColor(STATUS_PRELIM_FG)
        canvas.drawRightString(page_w - inset - 4 * mm, bar_y + 2.0 * mm, f"สถานะ: {status_th}")

        # Bottom divider line
        canvas.setStrokeColor(BORDER_SUBTLE)
        canvas.setLineWidth(0.55)
        canvas.line(inset, 68 * mm, page_w - inset, 68 * mm)
        canvas.restoreState()

        # Draw canonical section vector geometry untouched
        _draw(canvas, drawing_entities, labels, scale, origin)
        if source_notes:
            note_panel_top = _PLOT[3] * mm
            note_panel_bottom = _PLOT[1] * mm
            note_x = note_panel_x * mm
            canvas.setFillColor(SURFACE_ZEBRA)
            canvas.setStrokeColor(BORDER_SUBTLE)
            canvas.setLineWidth(0.5)
            canvas.roundRect(note_x, note_panel_bottom, note_panel_width * mm,
                             note_panel_top - note_panel_bottom, 2.0 * mm, fill=1, stroke=1)
            canvas.setFont(get_pdf_font_name(bold=True), 11.5)
            canvas.setFillColor(ACCENT_NAVY)
            canvas.drawString(note_x + 4 * mm, note_panel_top - 7 * mm, "ข้อมูลที่ต้องยืนยัน / SOURCE NOTES")
            baseline = note_panel_top - 15 * mm
            for note in source_notes:
                if baseline < note_panel_bottom + 5 * mm:
                    raise ValueError("A6: source review notes exceed the page capacity")
                canvas.setFont(heading_font if note in headings else note_font, note_size)
                canvas.setFillColor(ACCENT_NAVY if note in headings else INK_PRIMARY)
                canvas.drawString(note_x + 4 * mm, baseline, note)
                baseline -= 5.2 * mm

        # Bottom-left Section Notes card + exact 5m scale bar
        canvas.saveState()
        guard_codes = sorted({tag.partition("=")[2] for row in entities if "SECTION_TERRACE_GUARD" in _tags(row)
                              for tag in _tags(row) if tag.startswith("guard_code=")})
        note_rows = [
            "PRELIMINARY - NOT FOR CONSTRUCTION · แบบเบื้องต้น รอสถาปนิก/วิศวกรผู้มีใบอนุญาตตรวจสอบและลงนาม",
            "SOURCE: CANONICAL FINITE SECTION · CAD source mm / section levels m"
            + (f" · ราวระเบียง {', '.join(guard_codes)}" if guard_codes else ""),
            f"สถานะ: {humanize_warning(status)} ({status_th})"
            + (" · บ้านชั้นเดียว ไม่มีบันได (single storey, no stair)" if len(composition.floors) == 1 else ""),
        ]
        if any(row.dxftype() == "LINE" and "SECTION_GROUND" in _tags(row) for row in entities):
            ceiling_key = (" · CH = ความสูงฝ้าจาก FFL (m)"
                           if any("SECTION_CEILING_HEIGHT" in _tags(row) for row in entities) else "")
            split = any("SECTION_OUTSIDE_GROUND" in _tags(row) for row in entities)
            note_rows.append((f"DATUM 0.000 = ระดับอ้างอิงของแบบ · FFL = ผิวพื้นสำเร็จ · ดินร่าง {outside_ground / 1000:+.3f} ม. ใช้ค่าเดียวกับ X3 ไม่ใช่ระดับรังวัด"
                              if split and outside_ground is not None
                              else "Ground line follows the section datum (เส้นระดับดินอ้างอิงตามค่าระดับตัด)") + ceiling_key)
        if any("SECTION_VEHICLE_CLEARANCE" in _tags(row) for row in entities):
            note_rows.append("CLEAR = ความสูงใต้ชิ้นส่วนที่แนวตัดผ่าน (m) ไม่รวมท่อ โคม และทางลาด")
        if any("SECTION_GABLE_WALL" in _tags(row) for row in entities):
            note_rows.append("ผนังปิดจั่วถึงใต้หลังคา ชนิดผนังและจุดยึดรอวิศวกรตรวจสอบ (Gable closure: engineer review pending)")
        if any("SECTION_WALL_HEAD" in _tags(row) for row in entities):
            note_rows.append("Wall head joints: nonbearing / engineer review pending (รอยต่อหัวผนังรอวิศวกรตรวจสอบ)")
        # Six rows grow the card down to the scale bar. Any further row takes a tighter pitch.
        card_h = 34 * mm if len(note_rows) <= 5 else 39.2 * mm
        card_x, card_y, card_w = 14 * mm, 64 * mm - card_h, 246 * mm
        pitch = min(5.2 * mm, (card_h - 12.5 * mm) / (len(note_rows) - 1))
        canvas.setFillColor(SURFACE_ZEBRA)
        canvas.setStrokeColor(BORDER_SUBTLE)
        canvas.setLineWidth(0.5)
        canvas.roundRect(card_x, card_y, card_w, card_h, 2.0 * mm, fill=1, stroke=1)
        canvas.setFont(get_pdf_font_name(bold=True), 11.5)
        canvas.setFillColor(ACCENT_NAVY)
        canvas.drawString(card_x + 3.5 * mm, card_y + card_h - 5.2 * mm, "หมายเหตุรูปตัดอาคารและระดับอ้างอิง (Section Notes & Levels)")
        canvas.setFont(get_pdf_font_name(), 10.5)
        canvas.setFillColor(INK_PRIMARY)
        for r_i, line in enumerate(note_rows):
            canvas.drawString(card_x + 3.5 * mm, card_y + card_h - 10.5 * mm - r_i * pitch, f"• {line}")

        # Exact 5 m physical scale bar below notes card
        canvas.setStrokeColor(INK_PRIMARY)
        canvas.setFillColor(INK_PRIMARY)
        canvas.setLineWidth(0.6)
        canvas.line(20 * mm, 22 * mm, (20 + 5000 / scale) * mm, 22 * mm)
        for step in range(6):
            x = (20 + step * 1000 / scale) * mm
            canvas.line(x, 20.5 * mm, x, 23.5 * mm)
        canvas.setFont(get_pdf_font_name(bold=True), 8.0)
        canvas.drawString(20 * mm, 15.5 * mm, f"5 m scale bar  (มาตราส่วน 1:{scale})")

        # Compact IngeTrazo bottom-right Title Block
        tb_x, tb_y, tb_w, tb_h = 266 * mm, 14 * mm, 140 * mm, 50 * mm
        canvas.setFillColorRGB(1.0, 1.0, 1.0)
        canvas.setStrokeColor(SLATE_HEADER)
        canvas.setLineWidth(0.8)
        canvas.roundRect(tb_x, tb_y, tb_w, tb_h, 2.0 * mm, fill=1, stroke=1)
        label_col_w = 34.0 * mm
        tb_rows = [
            ("โครงการ / PROJECT", short_ids(source.project_name or source.project_code or "SCAFFOLD")),
            ("แบบแสดง / DRAWING", f"A6 · {title_clean}"),
            ("แผ่นที่ / SHEET", f"{index} OF {len(views)}"),
            ("มาตราส่วน / SCALE", f"SCALE 1:{scale} / SPEC V{source.spec_version}"),
            ("อ้างอิง / RUN", f"RUN {source.design_run_id.hex[:8].upper()}"),
        ]
        row_h = tb_h / len(tb_rows)
        canvas.setStrokeColor(BORDER_SUBTLE)
        canvas.setLineWidth(0.5)
        canvas.line(tb_x + label_col_w, tb_y, tb_x + label_col_w, tb_y + tb_h)
        for idx_r, (lbl, val) in enumerate(tb_rows):
            ry_top = tb_y + tb_h - idx_r * row_h
            ry_bot = ry_top - row_h
            if idx_r > 0:
                canvas.setStrokeColor(BORDER_SUBTLE)
                canvas.setLineWidth(0.45)
                canvas.line(tb_x, ry_top, tb_x + tb_w, ry_top)
            canvas.setFillColor(SURFACE_ZEBRA)
            canvas.rect(tb_x + 0.5, ry_bot + 0.4, label_col_w - 0.8, row_h - 0.8, fill=1, stroke=0)
            canvas.setFont(get_pdf_font_name(bold=True), 7.8)
            canvas.setFillColor(INK_SECONDARY)
            canvas.drawString(tb_x + 2.2 * mm, ry_bot + row_h * 0.32, lbl)
            canvas.setFont(get_pdf_font_name(bold=(idx_r in (0, 1))), 8.2)
            canvas.setFillColor(INK_PRIMARY)
            disp_val = val if len(val) <= 40 else val[:39] + "…"
            canvas.drawString(tb_x + label_col_w + 2.5 * mm, ry_bot + row_h * 0.32, disp_val)

        canvas.setFont(get_pdf_font_name(), 7.5)
        canvas.setFillColor(INK_MUTED)
        canvas.drawString(
            inset,
            5.5 * mm,
            f"จัดทำโดย SCAFFOLD (แบบเบื้องต้น รอสถาปนิก/วิศวกรผู้มีใบอนุญาตตรวจสอบและลงนาม) · {short_audit_ref(audit_tag)}",
        )
        canvas.restoreState()
        sections.append({"layout_name": view.layout_name, "scale": scale, "source_status": status, "gaps": gaps})
    canvas.save()
    return finalize_archival_pdf(buffer.getvalue(), layers=_VIEW_LAYERS), sections, overall_status
