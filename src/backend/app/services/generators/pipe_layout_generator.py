"""PIPE-LAYOUT PDF generator.

The generator renders a SanitaryRouteModel. It does not calculate plumbing
routes directly; source normalization and preliminary route derivation live in
``sanitary_route_model.py`` so tests can inspect them before PDF rendering.
"""

from __future__ import annotations

import io
import logging
import math
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import replace

from reportlab.lib.colors import Color, HexColor
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.base import BaseGeometry

from app.services.cross_artifact_trace import build_sanitary_artifact_trace
from app.services.generators.pipe_line_sheet import SHEETS as LINE_SHEETS
from app.services.generators.pipe_line_sheet import draw_line_list, line_register, valve_rows
from app.services.generators.pipe_quantities import floor_span, route_quantities, takeoff_floor
from app.services.generators.base import (
    BaseGenerator,
    GeneratorInput,
    GeneratorResult,
)
from app.services.generators.drawing_conventions import (
    CAD_VIEWPORT_FIT_PADDING,
    MM_PER_M,
    choose_sheet_orientation,
    paper_size_pt,
    select_plan_drawing_scale,
)
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    DRAFTING_INK,
    DRAFTING_SECONDARY,
    INK_PRIMARY,
    INK_SECONDARY,
    SheetTypography,
    adaptive_sheet_viewport_mm,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_table,
    fit_go_eng_panel_table_rows,
    humanize_status_label,
    humanize_warning,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.site_storm_sheet import draw_storm_sheet, has_storm_sheet
from app.services.generators.site_works_sheet import (
    draw_site_profiles,
    draw_site_system_views,
    draw_site_works_sheet,
)
from app.services.generators.site_parts_sheet import draw_site_parts_sheet
from app.services.generators.fixture_connection_sheet import (
    draw_fixture_connections,
    fixture_connections,
)
from app.services.generators.wet_room_sheet import (
    draw_wet_room_elevations,
    draw_wet_room_plan,
    wet_room_views,
)
from app.services.generators.sanitary_route_model import (
    SanitaryRouteModel,
    SanitaryRoom,
    build_sanitary_route_model,
    with_riser_labels,
)
from app.services.sanitary_site_works import drafted_site_works

logger = logging.getLogger("scaffold.generators.pipe_layout")
_OVERVIEW_PLAN_RATIO = 0.59


class PipeLayoutGenerator(BaseGenerator):
    """Generate a source-driven sanitary/plumbing pipe layout PDF."""

    def document_code(self) -> str:
        return "PIPE-LAYOUT"

    def document_name(self) -> str:
        return "Pipe Layout (Sanitary/Plumbing)"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        """Generate a PDF from a SanitaryRouteModel."""
        route_model = build_sanitary_route_model(input_data)
        model_payload = route_model.to_payload()
        artifact_trace = build_sanitary_artifact_trace(route_model)
        route_model = with_riser_labels(route_model)
        register = ((input_data.calc_results or {}).get("sanitary") or {}).get("route_measurements") or {}
        site_works = drafted_site_works(register)
        entry = next((n for n in (site_works or {}).get("nodes", []) if n["kind"] == "house_entry"), None)
        if entry:
            # The draft symbol stood at the far end of the header. Show the supply where the pump feeds it.
            route_model = replace(route_model, nodes=[
                replace(node, x_m=entry["x_m"], y_m=entry["y_m"]) if node.node_type == "water_supply" else node
                for node in route_model.nodes])

        buf = io.BytesIO()
        min_x, min_y, max_x, max_y = self._model_bounds(route_model)
        sheet_orientation = choose_sheet_orientation(
            # Square plans also benefit from the portrait title band and
            # full-width route register when the nominal scale is 1:50.
            (max_x - min_x) * 1000.0, (max_y - min_y) * 1000.0,
            portrait_ratio_threshold=0.93,
        )
        page_size = paper_size_pt("A3", sheet_orientation)
        w, h = page_size
        is_prelim = (
            self.is_preliminary(input_data.spec_json)
            or route_model.source_status != "engineer_verified"
        )
        c = pdf_canvas.Canvas(buf, pagesize=page_size)
        c.setTitle(f"Pipe Layout - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")

        header = self.get_common_header(
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            design_run_id=input_data.design_run_id,
            spec_version=input_data.spec_version,
        )
        c.setSubject(header["audit_tag"])
        floors = sorted({fixture.floor_number for fixture in route_model.fixtures})
        floor_views = [self._floor_view(route_model, number) for number in floors]
        if not floor_views:
            floor_views = [route_model]
        wet_rooms = self._wet_rooms(route_model)
        drawing_scales: list[list[int]] = []
        for sheet_index, floor_model in enumerate(floor_views):
            if sheet_index:
                c.showPage()
            drawing_scales.append(self._draw_overview_sheet(
                c, w, h, input_data, floor_model, header, is_prelim,
                sheet_number=sheet_index + 1,
            ))
        detail_sheets = math.ceil(len(wet_rooms) / 2)
        for sheet_index in range(detail_sheets):
            c.showPage()
            room_pair = wet_rooms[sheet_index * 2 : sheet_index * 2 + 2]
            scales = self._draw_detail_sheet(
                c,
                w,
                h,
                input_data,
                route_model,
                room_pair,
                header,
                sheet_number=len(floor_views) + sheet_index + 1,
                is_prelim=is_prelim,
            )
            drawing_scales.append(scales)
        lines = line_register(register, route_model)
        valves = valve_rows(site_works, input_data.spec_json.get("boq_budget"))
        line_sheets = [(floor, view) for floor in sorted({line["floor"] for line in lines}) for view in LINE_SHEETS
                       if any(line["floor"] == floor and line["system"] in view[1] for line in lines)]
        drawn_sheets = len(floor_views) + detail_sheets
        for floor_number, view in line_sheets:
            drawn_sheets += 1
            c.showPage()
            drawing_scales.append([draw_line_list(
                self, c, input_data, route_model, register, lines, floor_number, view,
                valves if floor_number == line_sheets[0][0] and "supply" in view[1] else [], header, is_prelim,
                sheet_number=drawn_sheets)])
        c.setPageSize(page_size)
        if site_works and site_works.get("parts"):
            drawn_sheets += 1
            c.showPage()
            drawing_scales.append([draw_site_parts_sheet(
                self, c, w, h, input_data, site_works, route_model.segments, header, is_prelim,
                sheet_number=drawn_sheets)])
        bathrooms = wet_room_views(input_data, route_model)
        for room_index, room_view in enumerate(bathrooms):
            first = drawn_sheets + 2 * room_index + 1
            c.showPage()
            drawing_scales.append([draw_wet_room_plan(
                self, c, w, h, input_data, room_view, header, is_prelim, sheet_number=first)])
            c.showPage()
            drawing_scales.append([draw_wet_room_elevations(
                self, c, w, h, input_data, room_view, header, is_prelim, sheet_number=first + 1)])
        drawn_sheets += 2 * len(bathrooms)
        connections = fixture_connections(input_data, route_model)
        connection_floors = sorted({fixture["floor_number"] for fixture in connections})
        for floor_number in connection_floors:
            drawn_sheets += 1
            c.showPage()
            drawing_scales.append([draw_fixture_connections(
                self, c, w, h, input_data, [f for f in connections if f["floor_number"] == floor_number],
                header, is_prelim, sheet_number=drawn_sheets)])
        if site_works and has_storm_sheet(site_works):
            drawn_sheets += 1
            c.showPage()
            drawing_scales.append([draw_storm_sheet(
                self, c, w, h, input_data, site_works, header, is_prelim, sheet_number=drawn_sheets)])
        if site_works:
            c.showPage()
            drawing_scales.append([draw_site_works_sheet(
                self, c, w, h, input_data, site_works, header, is_prelim,
                    sheet_number=drawn_sheets + 1, segments=route_model.segments,
            )])
            c.showPage()
            draw_site_system_views(
                self, c, w, h, input_data, site_works, route_model.segments, header, is_prelim,
                sheet_number=drawn_sheets + 2,
            )
            c.showPage()
            draw_site_profiles(
                self, c, w, h, input_data, site_works, header, is_prelim,
                sheet_number=drawn_sheets + 3,
            )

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
                "fixture_count": len(route_model.fixtures),
                "route_segment_count": len(route_model.segments),
                "system_classes": sorted({segment.system_class for segment in route_model.segments}),
                "route_model_status": route_model.source_status,
                "source_status": route_model.source_status,
                "route_model_hash": model_payload["model_hash"],
                "route_validation": model_payload["validation"],
                "fixture_ids": [fixture.fixture_id for fixture in route_model.fixtures],
                "fixture_ids_by_tag": {
                    fixture.display_id: fixture.fixture_id for fixture in route_model.fixtures
                },
                "route_model_counts": model_payload["counts"],
                "source_notes": list(route_model.source_notes),
                **({"roof_vent": route_model.roof_vent} if route_model.roof_vent is not None else {}),
                **({"field_coordination": {
                    segment.segment_id: segment.source_ref["field_coordination"]
                    for segment in route_model.segments if "field_coordination" in segment.source_ref
                }} if any("field_coordination" in segment.source_ref for segment in route_model.segments) else {}),
                "sheet_size": "A3",
                "sheet_orientation": sheet_orientation,
                "drawing_scales": drawing_scales,
                "wet_room_count": len(wet_rooms),
                "sheet_count": drawn_sheets + (3 if site_works else 0),
                "overview_sheet_count": len(floor_views),
                "detail_sheet_count": detail_sheets,
                **({"line_sheet_count": len(line_sheets)} if line_sheets else {}),
                **({"bathroom_sheet_count": 2 * len(bathrooms), "bathroom_findings": {
                    room_view["name"]: room_view["findings"] for room_view in bathrooms if room_view["findings"]
                }} if bathrooms else {}),
                **({"connection_sheet_count": len(connection_floors)} if connection_floors else {}),
                **({"storm_sheet_count": 1} if has_storm_sheet(site_works) else {}),
                **({"parts_sheet_count": 1} if (site_works or {}).get("parts") else {}),
                "sanitary_artifact_trace": artifact_trace,
                **({"site_works": {key: register["site_works"].get(key) for key in ("status", "missing")}}
                   if register.get("site_works") else {}),
            },
        )

    def _draw_overview_sheet(
        self,
        c: pdf_canvas.Canvas,
        w: float,
        h: float,
        input_data: GeneratorInput,
        model: SanitaryRouteModel,
        header: dict[str, str],
        is_prelim: bool,
        *,
        sheet_number: int,
    ) -> list[int]:
        floor_number = min((fixture.floor_number for fixture in model.fixtures), default=None)
        orientation = "portrait" if h > w else "landscape"
        plan_w, plan_h, side_w, _ = adaptive_sheet_viewport_mm("A3", orientation, plan_width_ratio=_OVERVIEW_PLAN_RATIO)
        geometry = input_data.spec_json.get("architecture_geometry") or {}
        floor_ids = {row["id"] for row in geometry.get("floors", ())
                     if row.get("floor_number") == floor_number and row.get("id")}
        walls = [row for row in geometry.get("walls", ()) if row.get("floor_id") in floor_ids]
        # The scale selector already reserves 5% around the source geometry.
        # Keep the frame, heading and scale bar outside that padded viewport.
        plot_bottom, plot_top = 33.0, 29.0
        plot_h = plan_h * mm - plot_bottom - plot_top
        model_bounds = self._model_bounds(model, margin_m=0.0)
        if walls:
            x0, y0, x1, y1 = model_bounds
            for wall in walls:
                sx, sy = float(wall["start_x_m"]), float(wall["start_y_m"])
                ex, ey = float(wall["end_x_m"]), float(wall["end_y_m"])
                x0, y0 = min(x0, sx, ex), min(y0, sy, ey)
                x1, y1 = max(x1, sx, ex), max(y1, sy, ey)
            model_bounds = x0, y0, x1, y1
        scale = (self._view_scale(model_bounds, plan_w * mm - 24, plot_h)
                 if floor_number is not None else None)
        # Only a complete frozen XYZ register can supply a sheet quantity. Sum the same
        # rounded line items printed by BOQ-SAN, without treating this as a purchase length.
        register = ((input_data.calc_results or {}).get("sanitary") or {}).get("route_measurements") or {}
        axis_total = None
        groups = route_quantities(register)
        assigned = [(system.title(), f"DN{dn}", slope, qty, f"{length:.3f}")
                    for (level, system, dn, slope), (qty, length) in groups.items() if level == floor_number]
        if register.get("designed_terminal"):
            from app.services.mep_materializer import _sanitary_segment_geometry

            saved = {r["segment_id"]: r for r in register["rows"]}
            lengths: list[float] = []
            for segment in model.segments:
                row = saved[segment.segment_id]
                _, length, basis = _sanitary_segment_geometry(segment)
                if (basis != "source_xyz_centerline" or basis != row["length_basis"]
                        or round(length, 3) != row["length_m"] or row["system"] != segment.system_class
                        or row["diameter_mm"] != segment.diameter_mm or row["slope"] != segment.slope_label
                        or floor_span(row["floor"], row["from_floor"], row["to_floor"])
                        != floor_span(segment.floor_number, segment.start_floor_number, segment.end_floor_number)):
                    raise ValueError(f"Unverified XYZ route for {segment.segment_id}")
                if takeoff_floor(row) == floor_number:
                    lengths.append(row["length_m"])
            axis_total = math.fsum(lengths)
            if (sum(item[3] for item in assigned) != len(lengths)
                    or not math.isclose(math.fsum(float(item[4]) for item in assigned), axis_total, abs_tol=.0001)):
                raise ValueError("Sanitary floor schedule differs from BOQ-SAN")
        counts = Counter(
            (segment.system_class, segment.diameter_mm, segment.slope_label or "—")
            for segment in model.segments
        )
        risers = [seg for seg in model.segments if seg.is_interfloor_riser and seg.elevations_m]
        rows = assigned if axis_total is not None else [
            (system.title(), f"DN{diameter}", slope, total)
            for (system, diameter, slope), total in sorted(counts.items())
        ]
        headers = (("System", "Size", "Slope", "Qty", "XYZ (m)") if axis_total is not None
                   else ("System", "Size", "Slope", "Qty"))
        title = "ตารางแนวท่อ (Route Schedule)"
        # Show both ends on both plans. Only the lower schedule contributes the riser to BOQ-SAN.
        riser_title = "ท่อดิ่ง (Risers) · นับความยาวที่ชั้นล่างครั้งเดียว"
        riser_ratios = (85.5, 26, 55, 58.5, 49)
        riser_rows = [
            (seg.display_id, seg.diameter_mm,
             f"{min(z for z in seg.elevations_m if z is not None):.3f}",
             f"{max(z for z in seg.elevations_m if z is not None):.3f}",
             f"{saved[seg.segment_id]['length_m']:.3f}")
            for seg in risers
        ] if axis_total is not None else []
        # A full-width plan can carry both complete registers across its foot.
        # Leave space under the risers for the legend and north arrow.
        strip_h, summary_w = (226.0 if riser_rows else 174.0), 262.0
        legend_w = 274.0 if riser_rows else 190.0
        full_w = (plan_w + side_w + 4.0) * mm
        table_w = full_w - summary_w - legend_w - 8.0
        ratios = (1.15, 1.1, .95, .65, 1.15) if axis_total is not None else (1,) * len(headers)
        below = False
        if scale is not None and scale > 50:
            try:
                wide_scale = self._view_scale(model_bounds, full_w - 24, plot_h - strip_h)
                typography = SheetTypography.for_page((w, h))
                schedule_fits = fit_go_eng_panel_table_rows(
                    rows, width=table_w, height=strip_h - 14, col_ratios=ratios,
                    typo=typography, section_title=title,
                ) == len(rows)
                risers_fit = not riser_rows or fit_go_eng_panel_table_rows(
                    riser_rows, width=legend_w, height=strip_h - 128, col_ratios=riser_ratios,
                    typo=typography, section_title=riser_title,
                ) == len(riser_rows)
                if wide_scale <= scale and schedule_fits and risers_fit:
                    below, scale = True, wide_scale
            except ValueError:
                # A long unbreakable cell or tall plan still needs the sidebar.
                below = False
        plan, sidebar, typo = self._begin_sheet(
            c, w, h, input_data, header, title="SANITARY PIPE LAYOUT",
            sheet_code=f"SN-{sheet_number:02d}", is_prelim=is_prelim, show_side_panel=not below,
            scale_text=f"1:{scale}" if scale is not None else "NTS",
        )
        x, y, width, height = plan
        right_x, right_y, right_w, right_h = sidebar
        legend_x = x + width - legend_w
        if below:
            self._draw_summary(c, model, x, y + strip_h - 16, axis_total, compact=not riser_rows)
            self._draw_legend(c, legend_x, y + 110 if riser_rows else y + strip_h - 22)
            self._draw_north_arrow(c, x + width - 22, y + 28, 14)
            table_x, table_top, table_bottom = x + summary_w, y + strip_h - 8, y + 6
            y, height = y + strip_h, height - strip_h
        else:
            self._draw_summary(c, model, right_x, right_y + right_h - 18, axis_total)
            self._draw_legend(c, right_x, right_y + 142)
            self._draw_north_arrow(c, right_x + right_w - 22, right_y + 34, 14)
            table_x, table_top, table_bottom = right_x, right_y + right_h - 214, right_y + 154
            table_w = right_w
        schedule_y = draw_go_eng_panel_table(
            c, table_x, table_top, table_w,
            section_title=title, headers=headers, rows=rows,
            col_ratios=ratios if below else None,
            right_align_cols={3, 4} if axis_total is not None else {3},
            typo=typo, min_y=table_bottom, require_complete=True,
        )
        if riser_rows:
            draw_go_eng_panel_table(
                c, legend_x if below else right_x, table_top if below else schedule_y - 8,
                legend_w if below else right_w, section_title=riser_title,
                headers=("ID", "DN", "Z min (m)", "Z max (m)", "XYZ (m)"),
                rows=riser_rows, col_ratios=riser_ratios, right_align_cols={1, 2, 3, 4},
                typo=typo, min_y=table_top - (strip_h - 128) if below else right_y + 154,
                require_complete=True,
            )
        if scale is None:
            c.setFillColor(INK_PRIMARY)
            c.setFont(get_pdf_font_name(bold=True), 11.0)
            c.drawString(x + 8, y + height - 20, "Fixture positions required")
            return []
        mapper, _ = self._build_mapper(
            model, x + 12, y + plot_bottom, width - 24, height - plot_bottom - plot_top,
            drawing_scale=scale, model_bounds=model_bounds,
        )
        self._draw_panel_frame(c, x, y, width, height, f"Floor {floor_number} - wet rooms and risers", scale)
        c.saveState()
        c.setStrokeColorRGB(0.78, 0.78, 0.78)
        c.setLineWidth(0.55)
        for wall in walls:
            c.line(*mapper(float(wall["start_x_m"]), float(wall["start_y_m"])),
                   *mapper(float(wall["end_x_m"]), float(wall["end_y_m"])))
        c.restoreState()
        self._draw_route_model(
            c, model, mapper, show_segment_labels=False, show_annotations=False,
            label_bounds=(x + 8, y + 32, x + width - 8, y + height - 29),
        )
        self._draw_scale_bar(c, x + 12, y + 20, scale)
        return [scale]

    def _draw_detail_sheet(
        self,
        c: pdf_canvas.Canvas,
        w: float,
        h: float,
        input_data: GeneratorInput,
        model: SanitaryRouteModel,
        rooms: list[SanitaryRoom],
        header: dict[str, str],
        *,
        sheet_number: int,
        is_prelim: bool,
    ) -> list[int]:
        sheet_code = f"SN-{sheet_number:02d}"
        plan, _, _ = self._begin_sheet(
            c, w, h, input_data, header, title="WET-ROOM PIPE DETAILS",
            sheet_code=sheet_code, is_prelim=is_prelim, show_side_panel=False,
        )
        margin, panel_y, available_w, total_h = plan
        if h > w and len(rooms) > 1:
            # Portrait A3: stack 2 wet-room panels vertically so each gets full width!
            gap = 14.0
            panel_w = available_w
            panel_h = (total_h - gap) / 2.0
            panel_rects = [
                (margin, panel_y + panel_h + gap, panel_w, panel_h),
                (margin, panel_y, panel_w, panel_h),
            ]
        else:
            panel_h = total_h
            gap = 18.0 if len(rooms) > 1 else 0.0
            panel_w = (available_w - gap) / len(rooms)
            panel_rects = [(margin + idx * (panel_w + gap), panel_y, panel_w, panel_h) for idx in range(len(rooms))]

        scales: list[int] = []
        for room, (x, py, pw, ph) in zip(rooms, panel_rects, strict=True):
            detail = self._room_view(model, room.room_id)
            # A portrait pair has wide, shallow panels. Put both schedules
            # beside the plan when their fully wrapped contents fit vertically.
            notes_w = pw - 36
            side_w = 202.0
            beside = pw > ph and notes_w >= 680.0
            if beside:
                notes = self._detail_note_columns(detail, side_w, stacked=True)
                beside = 92.0 + 13.0 * sum(map(len, notes)) <= ph - 44.0
            if not beside:
                notes = self._detail_note_columns(detail, notes_w)
            notes_h = 0.0 if beside else max(104.0, 34.0 + 13.0 * max(map(len, notes)))
            plot_width = notes_w - (side_w + 20 if beside else 0)
            plot_height = ph - notes_h - 79.0
            if plot_height < 80.0:
                raise ValueError(f"PIPE-LAYOUT detail for {room.room_name} has no room for its complete schedule")
            bounds = self._model_bounds(detail, margin_m=0.05)
            # Use one uniform physical scale for room, branches and scale bar.
            # The overview retains the ordinary plan scale selection.
            width_m = max(bounds[2] - bounds[0], 1.0)
            height_m = max(bounds[3] - bounds[1], 1.0)
            detail_scale = None
            for candidate in (10, 15, 20, 25, 30):
                factor = MM_PER_M * mm * CAD_VIEWPORT_FIT_PADDING / candidate
                if max(width_m * factor, 2 * factor + 24) <= plot_width and height_m * factor <= plot_height:
                    detail_scale = candidate
                    break
            mapper, scale = self._build_mapper(
                detail,
                x + 18,
                py + notes_h + 35,
                plot_width,
                plot_height,
                drawing_scale=detail_scale,
                model_bounds=bounds,
            )
            scales.append(scale)
            self._draw_panel_frame(
                c,
                x,
                py,
                pw,
                ph,
                f"F{room.floor_number} {room.room_name} - fixture branches",
                scale,
            )
            self._draw_route_model(
                c, detail, mapper, show_segment_labels=True, show_annotations=False,
                label_bounds=(x + 10, py + notes_h + 30, x + plot_width + 26, py + ph - 26),
            )
            self._draw_scale_bar(c, x + 18, py + notes_h + 17, scale)
            if beside:
                note_x = x + pw - 18 - side_w
                self._draw_route_notes(c, note_x, py + ph - 54, side_w, notes, stacked=True)
            else:
                self._draw_route_notes(c, x + 18, py + notes_h - 14, notes_w, notes)
        return scales

    @staticmethod
    def _begin_sheet(
        c: pdf_canvas.Canvas,
        w: float,
        h: float,
        input_data: GeneratorInput,
        header: dict[str, str],
        *,
        title: str,
        sheet_code: str,
        is_prelim: bool,
        show_side_panel: bool,
        scale_text: str = "SEE VIEWS",
    ) -> tuple[tuple[float, float, float, float], tuple[float, float, float, float], SheetTypography]:
        status, _, _ = humanize_status_label("preliminary" if is_prelim else "engineer_verified")
        return draw_go_eng_hybrid_sheet_chrome(
            c, w, h,
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            drawing_title_th="ผังระบบท่อประปาและสุขาภิบาล",
            drawing_title_en=title,
            scale_text=scale_text,
            sheet_no=sheet_code,
            sheet_tag="A3P" if h > w else "A3L",
            status_text=status,
            short_ref=short_audit_ref(header["audit_tag"]),
            plan_width_ratio=_OVERVIEW_PLAN_RATIO,
            show_side_panel=show_side_panel,
        )

    def _draw_summary(
        self,
        c: pdf_canvas.Canvas,
        model: SanitaryRouteModel,
        x: float,
        y: float,
        axis_total: float | None = None,
        *,
        compact: bool = False,
    ) -> None:
        total_dfu = sum(fixture.dfu for fixture in model.fixtures)
        total_wsfu = sum(fixture.wsfu for fixture in model.fixtures)
        classes = ", ".join(sorted({segment.system_class for segment in model.segments}))
        status_disp = "แบบเบื้องต้น (Prelim)" if "prelim" in str(model.source_status).lower() else str(model.source_status).replace("_", " ").title()
        rows = [
            ("สุขภัณฑ์ (Fixtures)", str(len(model.fixtures))),
            ("หน่วยน้ำทิ้ง (DFU)", f"{total_dfu:.1f}"),
            ("หน่วยน้ำดี (WSFU)", f"{total_wsfu:.1f}"),
            ("แนวท่อที่แสดง (Segments)", str(len(model.segments))),
            ("ระบบ (Classes)", classes),
            ("สถานะ (Status)", status_disp),
        ]
        c.saveState()
        c.setFillColor(ACCENT_NAVY)
        c.setFont(get_pdf_font_name(bold=True), 14.0)
        c.drawString(x, y, "สรุประบบสุขาภิบาล (System Summary)")
        c.setFont(get_pdf_font_name(), 11.0)
        cursor = y - (16 if compact else 19)
        # Printed Thai glyphs can extend beyond their advance. Leave room
        # between the longest caption and every value in the same column.
        value_x = x + max(c.stringWidth(label, get_pdf_font_name(), 11.0) for label, _ in rows) + 4 * mm
        for label, value in rows:
            c.setFillColor(INK_SECONDARY)
            c.drawString(x, cursor, label)
            c.setFillColor(INK_PRIMARY)
            c.drawString(value_x, cursor, value[:32])
            cursor -= 13 if compact else 17

        c.setFillColor(ACCENT_NAVY)
        c.setFont(get_pdf_font_name(bold=True), 14.0)
        c.drawString(x, cursor - 8, "ข้อกำหนดแนวท่อ (Route Notes)")
        c.setFont(get_pdf_font_name(), 10.0)
        c.setFillColor(INK_PRIMARY)
        cursor -= 23 if compact else 24
        for row in (
            "• แยกสีท่อน้ำดี / น้ำทิ้ง / โสโครก / อากาศ",
            ("• Qty นับเฉพาะแนวที่ถอดในชั้นนี้ ยังไม่รวมข้อต่อและระยะเผื่อ" if axis_total is not None
             else "• ตรวจขนาด DN และความลาดชันจากตารางแนวท่อ"),
            (f"• รวมแกนท่อในแผ่นนี้ XYZ {axis_total:.3f} m ตาม BOQ-SAN" if axis_total is not None
             else "• แสดงท่อดิ่งหลัก ท่ออากาศ และช่องล้างท่อ"),
        ):
            c.drawString(x, cursor, row)
            cursor -= 13 if compact else 15
        c.restoreState()

    def _draw_route_model(
        self,
        c: pdf_canvas.Canvas,
        model: SanitaryRouteModel,
        mapper: Callable[[float, float], tuple[float, float]],
        *,
        show_segment_labels: bool,
        show_annotations: bool,
        label_bounds: tuple[float, float, float, float],
    ) -> None:
        room_label_boxes = self._draw_rooms(c, model, mapper, label_bounds=label_bounds, draw_labels=False)
        callouts = self._place_callouts(model, mapper, room_label_boxes, label_bounds)
        self._draw_segments(
            c,
            model,
            mapper,
            show_labels=show_segment_labels,
            extra_occupied=room_label_boxes + [self._callout_box(text, x, y)
                                                for x, y, text, _ in callouts],
            callout_leaders=[leader for _, _, _, leader in callouts],
            label_bounds=label_bounds,
        )
        self._draw_nodes_and_fixtures(c, model, mapper)
        self._draw_rooms(c, model, mapper, label_bounds=label_bounds, draw_boxes=False, draw_labels=True)
        for x, y, text, leader in callouts:
            self._draw_label_callout(c, x, y, text, leader)
        if show_annotations:
            self._draw_annotations(c, model, mapper)

    @staticmethod
    def _symbol_boxes(
        model: SanitaryRouteModel,
        mapper: Callable[[float, float], tuple[float, float]],
    ) -> list[tuple[float, float, float, float]]:
        """Reserve each printed symbol plus two points of label clearance."""
        extents = []
        for fixture in model.fixtures:
            x, y = mapper(fixture.x_m, fixture.y_m)
            half_w, half_h = (18, 14) if fixture.fixture_type == "shower" else (11, 9)
            extents.append((x - half_w, y - half_h, x + half_w, y + half_h))
        for node in model.nodes:
            x, y = mapper(node.x_m, node.y_m)
            extents.append((x - 8, y - 8, x + 8, y + 8))
        return extents

    def _draw_rooms(
        self,
        c: pdf_canvas.Canvas,
        model: SanitaryRouteModel,
        mapper: Callable[[float, float], tuple[float, float]],
        *,
        label_bounds: tuple[float, float, float, float],
        draw_boxes: bool = True,
        draw_labels: bool = True,
    ) -> list[tuple[float, float, float, float]]:
        label_boxes: list[tuple[float, float, float, float]] = []
        route_lines = [
            LineString([mapper(x, y) for x, y in segment.points])
            for segment in model.segments if len(segment.points) >= 2
        ]
        symbols = self._symbol_boxes(model, mapper)
        bold_font = get_pdf_font_name(bold=True)
        reg_font = get_pdf_font_name()
        for room in model.rooms:
            x1, y1 = mapper(room.x_m, room.y_m)
            x2, y2 = mapper(room.x_m + room.width_m, room.y_m + room.length_m)
            left, right = sorted((x1, x2))
            bottom, top = sorted((y1, y2))
            if draw_boxes:
                c.setFillColorRGB(0.97, 0.97, 0.96)
                c.setStrokeColorRGB(0.12, 0.12, 0.12)
                c.setLineWidth(1.2)
                c.rect(left, bottom, right - left, top - bottom, fill=1, stroke=1)
            title_text = room.room_name[:26]
            dim_text = f"{room.width_m:g} x {room.length_m:g} m"
            text_w = max(
                pdfmetrics.stringWidth(title_text, bold_font, 13.0),
                pdfmetrics.stringWidth(dim_text, reg_font, 10.0),
            )
            box_w = text_w + 12.0
            box_h = 30.0
            corners = [
                (left + 5.0, top - box_h - 4.0),
                (max(left + 5.0, right - box_w - 5.0), top - box_h - 4.0),
                (left + 5.0, bottom + 4.0),
                (max(left + 5.0, right - box_w - 5.0), bottom + 4.0),
            ]
            nearby = [
                (left + 4.0, top + 4.0),
                (left + 4.0, bottom - box_h - 4.0),
                (right + 4.0, top - box_h),
                (left - box_w - 4.0, top - box_h),
                (right + 4.0, bottom),
                (left - box_w - 4.0, bottom),
            ]

            def obscured_content(corner: tuple[float, float]) -> tuple[int, int, int, int, int]:
                x, y = corner
                extent = (x - 2.0, y - 2.0, x + box_w + 2.0, y + box_h + 2.0)
                label_zone = box(*extent)
                # A covered anchor cannot send a leader out through its own label.
                covered = sum(extent[0] <= (x0 + x1) / 2 <= extent[2]
                              and extent[1] <= (y0 + y1) / 2 <= extent[3]
                              for x0, y0, x1, y1 in symbols)
                return (covered, sum(self._boxes_intersect(extent, existing) for existing in label_boxes),
                        sum(self._boxes_intersect(extent, symbol) for symbol in symbols),
                        sum(line.intersects(label_zone) for line in route_lines),
                        int(corner in nearby))

            limits = (label_bounds[0] + 2, label_bounds[1] + 2,
                      label_bounds[2] - box_w - 2, label_bounds[3] - box_h - 2)
            candidates = [
                (x, y) for x, y in (*corners, *nearby)
                if limits[0] <= x <= limits[2] and limits[1] <= y <= limits[3]
            ]
            bx, by = min(candidates or corners, key=obscured_content)
            label_boxes.append((bx - 2.0, by - 2.0, bx + box_w + 2.0, by + box_h + 2.0))
            if draw_labels:
                c.setFillColorRGB(1.0, 1.0, 1.0)
                c.setStrokeColorRGB(0.85, 0.85, 0.85)
                c.setLineWidth(0.35)
                c.rect(bx - 1.5, by, box_w, box_h, fill=1, stroke=1)
                c.setFillColorRGB(0.05, 0.05, 0.05)
                c.setFont(bold_font, 13.0)
                c.drawString(bx + 3.0, by + 16.5, title_text)
                c.setFont(reg_font, 10.0)
                c.drawString(bx + 3.0, by + 4.0, dim_text)
        return label_boxes

    def _draw_segments(
        self,
        c: pdf_canvas.Canvas,
        model: SanitaryRouteModel,
        mapper: Callable[[float, float], tuple[float, float]],
        *,
        show_labels: bool,
        extra_occupied: list[tuple[float, float, float, float]] | None = None,
        callout_leaders: list[LineString] | None = None,
        label_bounds: tuple[float, float, float, float] | None = None,
    ) -> None:
        drawn_label_classes: set[tuple[str, int, str | None]] = set()
        occupied_label_boxes = list(extra_occupied or ())
        text_zones = [box(*bounds) for bounds in occupied_label_boxes]
        leaders = list(callout_leaders or ())
        for room in model.rooms:
            x1, y1 = mapper(room.x_m, room.y_m)
            x2, y2 = mapper(room.x_m + room.width_m, room.y_m + room.length_m)
            left, right = sorted((x1, x2))
            bottom, top = sorted((y1, y2))
            occupied_label_boxes.extend([
                (left - 2.0, bottom, left + 2.0, top),
                (right - 2.0, bottom, right + 2.0, top),
                (left, bottom - 2.0, right, bottom + 2.0),
                (left, top - 2.0, right, top + 2.0),
            ])
        labelled: list[tuple[str, float, float]] = []
        pipes: list[BaseGeometry] = []
        for segment in model.segments:
            c.setStrokeColor(self._system_color(segment.system_class))
            c.setLineWidth(2.8 if segment.system_class in {"soil", "drain"} else 2.1)
            if segment.source_status == "derived_preliminary":
                c.setDash(7, 3)
            else:
                c.setDash()
            mapped_points = [mapper(x, y) for x, y in segment.points]
            for start, end in zip(mapped_points, mapped_points[1:], strict=False):
                c.line(start[0], start[1], end[0], end[1])
            c.setDash()
            if len(mapped_points) >= 2:
                pipes.append(LineString(mapped_points))
            label_key = (segment.system_class, segment.diameter_mm, segment.slope_label)
            if show_labels and len(mapped_points) >= 2 and label_key not in drawn_label_classes:
                drawn_label_classes.add(label_key)
                lx, ly = mapped_points[min(1, len(mapped_points) - 1)]
                label = (
                    f"{segment.display_id} DN{segment.diameter_mm} "
                    f"{segment.slope_label or segment.system_class}"
                    if segment.display_id else segment.label[:42]
                )
                labelled.append((label, lx, ly))
        # Labels follow all the pipes, so a later pipe never runs through one.
        symbols = [box(*extent) for extent in self._symbol_boxes(model, mapper)] if labelled else []
        for label, lx, ly in labelled:
            found = (self._route_label_spot(label, lx, ly, occupied_label_boxes, label_bounds, leaders, text_zones,
                                            [*pipes, *symbols])
                     or self._route_label_spot(label, lx, ly, occupied_label_boxes, label_bounds, leaders, text_zones, []))
            # The same route remains identified in the panel's notes.
            if found is None:
                continue
            (label_x, label_y, label_box), leader = found
            if leader is not None:
                c.setStrokeColorRGB(0.35, 0.35, 0.35)
                c.setLineWidth(0.45)
                self._stroke_leader(c, leader)
                leaders.append(leader)
            left, bottom, right, top = label_box
            c.setFillColorRGB(1, 1, 1)
            c.rect(left, bottom, right - left, top - bottom, stroke=0, fill=1)
            c.setFillColorRGB(0.05, 0.05, 0.05)
            c.setFont(get_pdf_font_name(), 10.0)
            c.drawString(label_x, label_y, label)
            occupied_label_boxes.append(label_box)
            text_zones.append(box(*label_box))

    def _route_label_spot(
        self, label: str, x: float, y: float, occupied: list[tuple[float, float, float, float]],
        bounds: tuple[float, float, float, float] | None, leaders: list[LineString], text_zones: list[Polygon],
        keep_clear: list[BaseGeometry],
    ) -> tuple[tuple[float, float, tuple[float, float, float, float]], LineString | None] | None:
        """A free spot for one route label, with a leader when it does not stand beside its pipe."""
        taken = [*occupied, *(shape.bounds for line in keep_clear for shape in self._straight_parts(line))]
        for _ in range(24):
            placement = self._place_route_label(label, x, y, taken, bounds=bounds, leaders=leaders)
            if placement is None:
                return None
            if box(*placement[2]).distance(Point(x, y)) <= 8:
                return placement, None
            leader = self._clear_callout_leader((x, y), placement[2], placement[1] + 2, text_zones)
            if leader is not None:
                return placement, leader
            taken.append(placement[2])
        return None

    @staticmethod
    def _straight_parts(shape: BaseGeometry) -> list[BaseGeometry]:
        """Pipes run square to the plan, so the box around each straight part is the part itself."""
        if not isinstance(shape, LineString):
            return [shape]
        return [LineString(pair) for pair in zip(shape.coords, shape.coords[1:], strict=False)]

    def _place_callouts(
        self,
        model: SanitaryRouteModel,
        mapper: Callable[[float, float], tuple[float, float]],
        room_labels: list[tuple[float, float, float, float]],
        bounds: tuple[float, float, float, float],
    ) -> list[tuple[float, float, str, LineString]]:
        anchors = []
        occupied = room_labels + self._symbol_boxes(model, mapper)
        for fixture in model.fixtures:
            x, y = mapper(fixture.x_m, fixture.y_m)
            anchors.append((x, y, fixture.display_id or fixture.label[:18], 14.0,
                            self._fixture_label_offset(fixture.fixture_type)))
        fixture_ids = {fixture.fixture_id for fixture in model.fixtures}
        for node in model.nodes:
            if node.node_id.replace("N-", "") not in fixture_ids:
                x, y = mapper(node.x_m, node.y_m)
                anchors.append((x, y, self._display_label(node.label)[:24], 9.0, 8.0))
        pipe_lines = [
            LineString([mapper(px, py) for px, py in segment.points])
            for segment in model.segments if len(segment.points) >= 2
        ]
        text_zones = [box(*label) for label in room_labels]
        leaders: list[LineString] = []
        callouts = []
        left, bottom, right, top = bounds
        for x, y, text, preferred_dx, preferred_dy in anchors:
            width = self._callout_box(text, 0, 0)[2] + 1
            x_lanes = (preferred_dx, -width - 9, 34.0, -width - 31.0, 56.0, -width - 54.0,
                       left + 2 - x, right - width - 2 - x, 0.0, -width / 2)
            offsets: tuple[float, ...] = (-1, preferred_dy, 16, -19, 32, -35, 48, -51, 64, -67)
            offsets += tuple(offset for distance in range(80, math.ceil(top - bottom), 16)
                             for offset in (distance, -distance))
            # Search near the symbol in both axes before using distant edge
            # lanes. A free slot on the same row may be across the whole plan.
            positions = sorted(
                ((dx, dy) for dy in offsets for dx in x_lanes),
                key=lambda pos: math.hypot(pos[0] + width / 2, pos[1] + 1),
            )
            best = None
            for avoid_pipes in (True, False):
                for dx, dy in positions:
                    # Prefer short, uncrossed leaders within the local group.
                    # Keep a feasible crossing as a fallback for dense stacks.
                    distance = math.hypot(dx + width / 2, dy + 1)
                    if best is not None and distance >= best[0]:
                        break
                    label_x, label_y = x + dx, y + dy
                    label = self._callout_box(text, label_x, label_y)
                    if label[0] < left or label[1] < bottom or label[2] > right or label[3] > top:
                        continue
                    if any(self._boxes_intersect(label, other) for other in occupied):
                        continue
                    label_zone = box(*label)
                    if avoid_pipes and any(label_zone.intersects(pl) for pl in pipe_lines):
                        continue
                    if any(label_zone.intersects(leader) for leader in leaders):
                        continue
                    leader = self._clear_callout_leader((x, y), label, label_y + 1.0, text_zones)
                    if leader is None:
                        continue
                    score = distance + 36 * sum(leader.crosses(line) for line in leaders)
                    if best is None or score < best[0]:
                        best = score, label, label_zone, label_x, label_y, leader
                if best is not None:
                    break
            if best is None:
                raise ValueError(f"PIPE-LAYOUT cannot fit callout {text!r} in its drawing panel")
            _, label, label_zone, label_x, label_y, leader = best
            occupied.append(label)
            text_zones.append(label_zone)
            leaders.append(leader)
            callouts.append((label_x, label_y, text, leader))
        return callouts

    @staticmethod
    def _clear_callout_leader(
        anchor: tuple[float, float],
        label: tuple[float, float, float, float],
        end_y: float,
        text_zones: list[Polygon],
    ) -> LineString | None:
        ax, ay = anchor
        left, _, right, _ = label
        end_x = left - 0.8 if ax <= (left + right) / 2 else right + 0.8
        end = end_x, end_y
        barriers = [*text_zones, box(*label)]
        for points in ((anchor, end), (anchor, (end_x, ay), end), (anchor, (ax, end_y), end)):
            leader = LineString(points)
            if not any(leader.intersects(zone) for zone in barriers):
                return leader
        return None

    @staticmethod
    def _stroke_leader(c: pdf_canvas.Canvas, leader: LineString) -> None:
        start, *corners = leader.coords
        path = c.beginPath()
        path.moveTo(*start)
        for bend in corners:
            path.lineTo(*bend)
        c.drawPath(path)

    @staticmethod
    def _callout_box(text: str, x: float, y: float) -> tuple[float, float, float, float]:
        width = max(34.0, pdfmetrics.stringWidth(text, get_pdf_font_name(bold=True), 10.0) + 6)
        return x - 1, y - 5.5, x - 1 + width, y + 9.5

    @staticmethod
    def _place_route_label(
        text: str,
        anchor_x: float,
        anchor_y: float,
        occupied: list[tuple[float, float, float, float]],
        *,
        bounds: tuple[float, float, float, float] | None = None,
        leaders: list[LineString] | None = None,
    ) -> tuple[float, float, tuple[float, float, float, float]] | None:
        """Place one route label in a deterministic lane without collisions."""
        font_name = get_pdf_font_name()
        width = pdfmetrics.stringWidth(text, font_name, 10.0)
        height = 13.0
        candidates = [
            (4.0, 5.0),
            (4.0, 16.0),
            (4.0, -8.0),
            (4.0, 27.0),
            (-width - 5.0, 5.0),
            (-width - 5.0, 16.0),
            (-width - 5.0, -8.0),
            (4.0, -19.0),
        ]
        if bounds is not None:
            left, bottom, right, top = bounds
            x_offsets = (4.0, -width - 5.0, left + 2 - anchor_x, right - width - 2 - anchor_x)
            for distance in range(0, math.ceil(top - bottom), 12):
                for dy in (distance + 5, -distance - 8):
                    candidates.extend((dx, dy) for dx in x_offsets)
        for delta_x, delta_y in candidates:
            x = anchor_x + delta_x
            y = anchor_y + delta_y
            label_box = (x - 2, y - 2, x + width + 2, y + height + 2)
            if bounds is not None and (label_box[0] < left or label_box[1] < bottom
                                       or label_box[2] > right or label_box[3] > top):
                continue
            if any(PipeLayoutGenerator._boxes_intersect(label_box, other) for other in occupied):
                continue
            if leaders and any(leader.intersects(box(*label_box)) for leader in leaders):
                continue
            return x, y, label_box
        return None

    @staticmethod
    def _boxes_intersect(
        left: tuple[float, float, float, float],
        right: tuple[float, float, float, float],
    ) -> bool:
        return not (
            left[2] < right[0]
            or right[2] < left[0]
            or left[3] < right[1]
            or right[3] < left[1]
        )

    @staticmethod
    def _wet_rooms(model: SanitaryRouteModel) -> list:
        room_ids = {fixture.room_id for fixture in model.fixtures}
        return sorted(
            [room for room in model.rooms if room.room_id in room_ids],
            key=lambda room: (room.floor_number, room.room_name, room.room_id),
        )

    def _floor_view(self, model: SanitaryRouteModel, floor_number: int) -> SanitaryRouteModel:
        fixtures = [fixture for fixture in model.fixtures if fixture.floor_number == floor_number]
        fixture_ids = {fixture.fixture_id for fixture in fixtures}
        room_ids = {fixture.room_id for fixture in fixtures}
        nodes = [node for node in model.nodes if node.floor_number == floor_number]
        segments = [
            segment
            for segment in model.segments
            if segment.fixture_id in fixture_ids
            or segment.floor_number == floor_number
            or (segment.is_interfloor_riser and segment.elevations_m
                and floor_number in (segment.start_floor_number, segment.end_floor_number))
            or (segment.floor_number is None and "RISER" in segment.segment_id)
        ]
        annotations = [
            annotation
            for annotation in model.annotations
            if annotation.annotation_id.endswith(f"F{floor_number:02d}")
            or (annotation.annotation_id == "A-CO" and floor_number == min({fixture.floor_number for fixture in model.fixtures}))
            or any(fixture_id in annotation.annotation_id for fixture_id in fixture_ids)
        ]
        return replace(
            model,
            rooms=[room for room in model.rooms if room.room_id in room_ids],
            fixtures=fixtures,
            nodes=nodes,
            segments=segments,
            annotations=annotations,
        )

    def _room_view(self, model: SanitaryRouteModel, room_id: str) -> SanitaryRouteModel:
        room = next(room for room in model.rooms if room.room_id == room_id)
        fixtures = [fixture for fixture in model.fixtures if fixture.room_id == room_id]
        fixture_ids = {fixture.fixture_id for fixture in fixtures}
        segments = []
        x_min, x_max = room.x_m - 0.35, room.x_m + room.width_m + 0.35
        y_min, y_max = room.y_m - 0.35, room.y_m + room.length_m + 0.35
        for segment in model.segments:
            if segment.fixture_id not in fixture_ids:
                continue
            # Detail sheets are a presentation crop of the immutable route.
            # Clamp off-room points to the service boundary so the fixture plan
            # remains readable while the schedule retains the original route id.
            clipped: list[tuple[float, float]] = []
            for point_x, point_y in segment.points:
                point = (
                    min(max(point_x, x_min), x_max),
                    min(max(point_y, y_min), y_max),
                )
                if not clipped or point != clipped[-1]:
                    clipped.append(point)
            if len(clipped) >= 2:
                segments.append(replace(segment, points=clipped))
        annotations = [
            annotation
            for annotation in model.annotations
            if any(fixture_id in annotation.annotation_id for fixture_id in fixture_ids)
        ]
        return replace(
            model,
            rooms=[room],
            fixtures=fixtures,
            nodes=[],
            segments=segments,
            annotations=annotations,
        )

    def _draw_panel_frame(
        self,
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        width: float,
        height: float,
        title: str,
        scale: int,
    ) -> None:
        c.setStrokeColorRGB(0.15, 0.15, 0.15)
        c.setFillColorRGB(1.0, 1.0, 1.0)
        c.setLineWidth(0.8)
        c.rect(x, y, width, height, fill=1, stroke=1)
        c.setFillColorRGB(0.94, 0.95, 0.96)
        c.rect(x, y + height - 24, width, 24, fill=1, stroke=0)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 11.0)
        scale_text = f"SCALE 1:{scale}"
        text_y = y + height - 17
        scale_width = c.stringWidth(scale_text, get_pdf_font_name(bold=True), 11.0)
        self._draw_fitted_text(
            c, x + 8, text_y, title, width - scale_width - 25.0,
            preferred_size=11.0, minimum_size=10.0, bold=True,
        )
        c.setFont(get_pdf_font_name(bold=True), 11.0)
        c.drawRightString(x + width - 8, text_y, scale_text)

    @staticmethod
    def _detail_note_columns(
        model: SanitaryRouteModel, width: float, *, stacked: bool = False,
    ) -> tuple[list[str], list[str]]:
        font = get_pdf_font_name()
        route_width = width if stacked else width * 0.56
        fixture_width = width if stacked else width - route_width - 12.0
        routes: list[str] = []
        seen: set[tuple[str, int, str | None, str]] = set()
        for segment in model.segments:
            key = (segment.system_class, segment.diameter_mm, segment.slope_label, segment.source_status)
            if key in seen:
                continue
            seen.add(key)
            status = "PRELIM" if segment.source_status == "derived_preliminary" else segment.source_status.upper()
            parts = [segment.display_id, segment.system_class.upper(), f"DN{segment.diameter_mm}",
                     segment.slope_label, f"[{status}]"]
            routes.extend(simpleSplit(" ".join(part for part in parts if part), font, 10.0, route_width))

        fixtures: list[str] = []
        for fixture in model.fixtures:
            has_uuid = bool(re.search(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-", str(fixture.fixture_id)))
            primary = (
                f"{fixture.display_id} ({fixture.fixture_type.replace('_', ' ').title()})"
                if has_uuid and fixture.display_id
                else (fixture.label if has_uuid else fixture.fixture_id)
            )
            secondary = (
                f"{fixture.dfu:g} DFU / {fixture.wsfu:g} WSFU"
                if has_uuid and fixture.display_id
                else f"{fixture.display_id or fixture.label} | {fixture.dfu:g} DFU / {fixture.wsfu:g} WSFU"
            )
            fixtures.extend(simpleSplit(primary, font, 10.0, fixture_width))
            fixtures.extend(simpleSplit(secondary, font, 10.0, fixture_width))

        return routes, fixtures

    @staticmethod
    def _draw_route_notes(
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        width: float,
        notes: tuple[list[str], list[str]],
        *,
        stacked: bool = False,
    ) -> None:
        font = get_pdf_font_name()
        for column_x, title, lines in zip(
            (x, x if stacked else x + width * 0.56 + 12.0),
            ("ตารางแนวท่อ (Route Schedule)", "สุขภัณฑ์ (Fixtures)"),
            notes,
            strict=True,
        ):
            c.setFillColor(ACCENT_NAVY)
            c.setFont(get_pdf_font_name(bold=True), 14.0)
            c.drawString(column_x, y, title)
            c.setFillColor(INK_PRIMARY)
            c.setFont(font, 10.0)
            for index, line in enumerate(lines):
                c.drawString(column_x, y - 15.0 - 13.0 * index, line)
            if stacked:
                y -= 38.0 + 13.0 * len(lines)

    @staticmethod
    def _draw_fitted_text(
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        text: str,
        max_width: float,
        *,
        preferred_size: float,
        minimum_size: float,
        bold: bool = False,
    ) -> None:
        """Draw complete audit text without clipping or silent truncation."""
        font_name = get_pdf_font_name(bold=bold)
        font_size = preferred_size
        while (
            font_size > minimum_size
            and pdfmetrics.stringWidth(text, font_name, font_size) > max_width
        ):
            font_size = max(minimum_size, font_size - 0.2)
        if pdfmetrics.stringWidth(text, font_name, font_size) > max_width:
            raise ValueError(
                f"PIPE-LAYOUT fixture audit text exceeds its panel width: {text!r}"
            )
        c.setFont(font_name, font_size)
        c.drawString(x, y, text)

    def _draw_nodes_and_fixtures(
        self,
        c: pdf_canvas.Canvas,
        model: SanitaryRouteModel,
        mapper: Callable[[float, float], tuple[float, float]],
    ) -> None:
        fixture_ids = {fixture.fixture_id for fixture in model.fixtures}
        for fixture in model.fixtures:
            x, y = mapper(fixture.x_m, fixture.y_m)
            c.setStrokeColorRGB(0.05, 0.05, 0.05)
            c.setFillColorRGB(0.90, 0.96, 1.0)
            if fixture.fixture_type == "water_closet":
                c.ellipse(x - 9, y - 7, x + 9, y + 7, fill=1, stroke=1)
            elif fixture.fixture_type == "shower":
                c.roundRect(x - 16, y - 12, 32, 24, 4, fill=1, stroke=1)
            elif fixture.fixture_type == "floor_drain":
                c.rect(x - 5, y - 5, 10, 10, fill=1, stroke=1)
            else:
                c.circle(x, y, 7, fill=1, stroke=1)

        for node in model.nodes:
            if node.node_id.replace("N-", "") in fixture_ids:
                continue
            x, y = mapper(node.x_m, node.y_m)
            c.setFillColorRGB(1.0, 1.0, 1.0)
            c.setStrokeColorRGB(0.05, 0.05, 0.05)
            c.setLineWidth(1)
            c.circle(x, y, 6, fill=1, stroke=1)

        for segment in model.segments:
            if segment.is_interfloor_riser and segment.elevations_m and len(set(segment.points)) == 1:
                x, y = mapper(*segment.points[0])
                c.setFillColor(self._system_color(segment.system_class))
                c.circle(x, y, 3.2, fill=1, stroke=0)

    @staticmethod
    def _display_label(label: str) -> str:
        labels = {
            "main stack": "ท่อดิ่งหลัก (Main Stack)",
            "vent riser": "ท่ออากาศ (Vent Riser)",
            "cleanout": "ช่องล้างท่อ (Cleanout)",
            "main water supply": "ท่อน้ำดีหลัก (Supply)",
            "septic_tank_or_public": "ถังบำบัด / ท่อสาธารณะ",
        }
        key = label.strip().lower()
        return labels.get(key, humanize_warning(label) if "_" in label else label)

    @staticmethod
    def _fixture_label_offset(fixture_type: str) -> float:
        offsets = {
            "water_closet": 8.0,
            "lavatory": -14.0,
            "shower": -18.0,
            "floor_drain": 12.0,
            "kitchen_sink": -14.0,
        }
        return offsets.get(fixture_type, 8.0)

    @staticmethod
    def _draw_label_callout(
        c: pdf_canvas.Canvas,
        label_x: float,
        label_y: float,
        text: str,
        leader: LineString,
    ) -> None:
        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(0.4)
        PipeLayoutGenerator._stroke_leader(c, leader)
        c.setFillColorRGB(1.0, 1.0, 1.0)
        left, bottom, right, top = PipeLayoutGenerator._callout_box(text, label_x, label_y)
        c.rect(left, bottom, right - left, top - bottom, fill=1, stroke=0)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 10.0)
        c.drawString(label_x, label_y - 2, text)

    def _draw_annotations(
        self,
        c: pdf_canvas.Canvas,
        model: SanitaryRouteModel,
        mapper: Callable[[float, float], tuple[float, float]],
    ) -> None:
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(), 10.0)
        for annotation in model.annotations:
            x, y = mapper(annotation.x_m, annotation.y_m)
            c.drawString(x + 3, y + 3, annotation.text[:44])

    def _draw_legend(self, c: pdf_canvas.Canvas, x: float, y: float) -> None:
        c.saveState()
        c.setFillColor(ACCENT_NAVY)
        c.setFont(get_pdf_font_name(bold=True), 14.0)
        c.drawString(x, y, "สัญลักษณ์ระบบท่อ (Legend)")
        cursor = y - 19
        for system_class, label in (
            ("supply", "ท่อน้ำดี (Cold water supply)"),
            ("drain", "ท่อน้ำทิ้ง (Drain / waste)"),
            ("soil", "ท่อโสโครก (Soil pipe)"),
            ("vent", "ท่ออากาศ (Vent to roof)"),
        ):
            c.setStrokeColor(self._system_color(system_class))
            c.setLineWidth(2.6)
            c.line(x, cursor + 4, x + 34, cursor + 4)
            c.setFillColor(INK_PRIMARY)
            c.setFont(get_pdf_font_name(), 10.5)
            c.drawString(x + 42, cursor, label)
            cursor -= 17
        c.setStrokeColorRGB(0.25, 0.25, 0.25)
        c.setLineWidth(1.6)
        c.setDash(7, 3)
        c.line(x, cursor + 4, x + 34, cursor + 4)
        c.setDash()
        c.setFillColor(INK_SECONDARY)
        c.setFont(get_pdf_font_name(), 10.0)
        c.drawString(x + 42, cursor, "แนวท่อเบื้องต้น (Preliminary)")
        c.drawString(x + 42, cursor - 14, "(รอวิศวกรสุขาภิบาลยืนยัน)")
        c.restoreState()

    def _build_mapper(
        self,
        model: SanitaryRouteModel,
        page_x: float,
        page_y: float,
        page_w: float,
        page_h: float,
        *,
        drawing_scale: int | None = None,
        model_bounds: tuple[float, float, float, float] | None = None,
    ) -> tuple[Callable[[float, float], tuple[float, float]], int]:
        model_bounds = model_bounds or self._model_bounds(model)
        min_x, min_y, max_x, max_y = model_bounds
        model_w = max(max_x - min_x, 1.0)
        model_h = max(max_y - min_y, 1.0)
        denominator = drawing_scale or self._view_scale(model_bounds, page_w, page_h)
        scale = MM_PER_M * mm / denominator
        offset_x = page_x + (page_w - model_w * scale) / 2
        offset_y = page_y + (page_h - model_h * scale) / 2

        def mapper(x_m: float, y_m: float) -> tuple[float, float]:
            return (offset_x + (x_m - min_x) * scale, offset_y + (y_m - min_y) * scale)

        return mapper, denominator

    @staticmethod
    def _view_scale(model_bounds: tuple[float, float, float, float], page_w: float, page_h: float) -> int:
        x0, y0, x1, y1 = model_bounds
        return select_plan_drawing_scale(
            (0.0, 0.0, max(x1 - x0, 1.0) * MM_PER_M, max(y1 - y0, 1.0) * MM_PER_M),
            viewport_width_mm=page_w / mm,
            viewport_height_mm=page_h / mm,
        )

    @staticmethod
    def _model_bounds(model: SanitaryRouteModel, *, margin_m: float = 0.75) -> tuple[float, float, float, float]:
        xs: list[float] = []
        ys: list[float] = []
        for room in model.rooms:
            xs.extend([room.x_m, room.x_m + room.width_m])
            ys.extend([room.y_m, room.y_m + room.length_m])
        for fixture in model.fixtures:
            xs.append(fixture.x_m)
            ys.append(fixture.y_m)
        for node in model.nodes:
            xs.append(node.x_m)
            ys.append(node.y_m)
        for segment in model.segments:
            for x_m, y_m in segment.points:
                xs.append(x_m)
                ys.append(y_m)
        if not xs or not ys:
            return (0.0, 0.0, 10.0, 10.0)
        return (min(xs) - margin_m, min(ys) - margin_m, max(xs) + margin_m, max(ys) + margin_m)

    @staticmethod
    def _system_color(system_class: str) -> Color:
        # Keep the plan and legend distinguishable on paper with lower-chroma ink.
        colors = {
            "supply": HexColor("#3F667A"),
            "drain": HexColor("#7B4E41"),
            "soil": DRAFTING_INK,
            "vent": HexColor("#5C5675"),
            "storm": HexColor("#4B6B45"),
        }
        return colors.get(system_class, DRAFTING_SECONDARY)

    @staticmethod
    def _draw_north_arrow(
        c: pdf_canvas.Canvas,
        cx: float,
        cy: float,
        size: float,
    ) -> None:
        """Draw a simple north arrow."""
        c.saveState()
        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(1)
        path = c.beginPath()
        path.moveTo(cx, cy + size)
        path.lineTo(cx - size / 3, cy)
        path.lineTo(cx + size / 3, cy)
        path.close()
        c.drawPath(path, fill=1, stroke=1)
        c.setFont(get_pdf_font_name(bold=True), 10.5)
        c.drawCentredString(cx, cy + size + 5, "N")
        c.restoreState()

    @staticmethod
    def _draw_scale_bar(
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        scale: int,
    ) -> None:
        """Draw two one-metre segments using the view's transform."""
        c.saveState()
        segment_w = MM_PER_M * mm / scale
        c.setStrokeColorRGB(0.05, 0.05, 0.05)
        c.setLineWidth(1)
        for index in range(2):
            fill = index % 2 == 0
            c.setFillColorRGB(0.05, 0.05, 0.05) if fill else c.setFillColorRGB(1.0, 1.0, 1.0)
            c.rect(x + index * segment_w, y, segment_w, 6, fill=1 if fill else 0, stroke=1)
        c.setFillColorRGB(0.05, 0.05, 0.05)
        c.setFont(get_pdf_font_name(bold=True), 10.0)
        c.drawString(x, y - 12, "0")
        c.drawString(x + 2 * segment_w, y - 12, "2 m")
        c.restoreState()
