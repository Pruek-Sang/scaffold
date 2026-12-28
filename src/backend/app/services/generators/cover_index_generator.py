"""A-00 Project 3D Cover & A-01 Drawing Index / Thai Architectural Symbols Legend Generator (PDF/A-2b)."""

from __future__ import annotations

import io
import logging
from collections.abc import Sequence
from typing import Any

from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
from app.services.generators.cover_sheet_content import (
    INDEX_HEADERS,
    discipline_rows,
    draw_symbols,
    draw_views,
    draw_workbook_note,
    index_layout,
    index_rows,
    missing_note,
    room_area_note,
    paginate,
    view_angles,
    view_bounds,
)
from app.services.calculators.province_basis import named_province
from app.services.generators.document_labels import short_ids
from app.services.generators.drawing_conventions import (
    CONVENTION_VERSION,
    build_audit_tag,
)
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    BORDER_SUBTLE,
    INK_MUTED,
    INK_PRIMARY,
    INK_SECONDARY,
    SLATE_HEADER,
    SURFACE_CARD,
    SURFACE_TINT_AMBER,
    SURFACE_ZEBRA,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    fit_go_eng_panel_table_rows,
    project_lines,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.house_traits import house_style
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas as pdf_canvas

logger = logging.getLogger(__name__)

# A catalog house is a reference design: it has no plot and nobody has signed it.
_REFERENCE_PLACE_TH = "ที่ตั้งอ้างอิง กรุงเทพมหานคร (ยังไม่มีที่ดินจริง)"
_UNSIGNED_TH = "รอสถาปนิกและวิศวกรลงนาม"

_ROOF_LABEL_TH: dict[str, str] = {
    "hip_roof": "หลังคาทรงปั้นหยา (Hip Roof)",
    "hip": "หลังคาทรงปั้นหยา (Hip Roof)",
    "gable_roof": "หลังคาทรงจั่ว (Gable Roof)",
    "gable": "หลังคาทรงจั่ว (Gable Roof)",
    "mono_pitch": "หลังคาเพิงหมาแหงน / โมเดิร์น (Mono-Pitch)",
    "mono_pitch_roof": "หลังคาเพิงหมาแหงน / โมเดิร์น (Mono-Pitch)",
    "flat": "หลังคาแบน (Flat Roof)",
    "flat_roof": "หลังคาแบน (Flat Roof)",
    "modern_parapet": "หลังคาโมเดิร์นซ่อนหลังคา (Modern Parapet)",
}

def _extract_val(raw: Any, default: Any = None) -> Any:
    if isinstance(raw, dict) and "value" in raw:
        return raw["value"] if raw["value"] is not None else default
    return raw if raw is not None else default


def _rgb_image_reader(png_bytes: bytes) -> ImageReader:
    """Convert PNG bytes to opaque RGB PIL image for strict PDF/A-2b compliance (zero alpha channel)."""
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=93, optimize=True)
    out.seek(0)
    return ImageReader(out)


def _main_roof(rows: list[dict[str, Any]]) -> dict[str, Any]:
    main_rows = [row for row in rows if row.get("plane_label") != "R2-CARPORT"]
    return next((row for row in main_rows if row.get("plane_label") == "R1"), main_rows[0] if main_rows else {})


def _cover_roof_label(spec: dict[str, Any], architecture: dict[str, Any], scene: dict[str, Any]) -> str:
    main_face = _main_roof([
        face for face in scene.get("roof_planes") or []
        if face.get("source_status") != "preliminary_envelope"
    ])
    ancillary = architecture.get("ancillary_geometry") or {}
    frozen = _main_roof(ancillary.get("roof_planes") or architecture.get("roof_planes") or [])
    properties = frozen.get("properties") or {}
    solved = properties.get("solved_geometry") or {}
    raw_roof = spec.get("roof")
    roof = raw_roof if isinstance(raw_roof, dict) else {}
    family = str(main_face.get("roof_family") or solved.get("roof_family") or "").lower()
    if main_face:
        if family in {"mono_pitch", "flat"} and any(
            wall.get("floor_id") == main_face["floor_id"] for wall in scene.get("parapet_walls") or []
        ):
            return _ROOF_LABEL_TH["modern_parapet"]
        return _ROOF_LABEL_TH.get(family, "รูปแบบหลังคารอตรวจสอบ")

    style = _extract_val(properties.get("roof_style") or roof.get("roof_style"))
    if properties.get("parapet") is True or style in {"modern_parapet", "parapet", "hidden_roof"}:
        return _ROOF_LABEL_TH["modern_parapet"]
    roof_type = family or frozen.get("roof_type_code") or _extract_val(
        roof.get("roof_type") or roof.get("type") or spec.get("roof_type")
    )
    return _ROOF_LABEL_TH.get(str(roof_type).lower(), "รูปแบบหลังคารอตรวจสอบ")


class CoverIndexGenerator(BaseGenerator):
    """Generate A-00 3D Shaded Cover + A-01 Drawing Index & Thai Architectural Symbols Legend."""

    def document_code(self) -> str:
        return "A-00"

    def document_name(self) -> str:
        return "ปกแบบ 3 มิติ และสารบัญแบบ (3D Cover & Drawing Index)"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        audit_tag = build_audit_tag(
            input_data.project_code,
            input_data.spec_version,
            input_data.design_run_id,
            input_data.export_id,
        )
        page_size = landscape(A3)
        page_w, page_h = page_size
        buf = io.BytesIO()
        c = pdf_canvas.Canvas(buf, pagesize=page_size)
        c.setTitle(f"A-00 Project Cover & Drawing Index - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")

        reg = get_pdf_font_name(bold=False)
        bold = get_pdf_font_name(bold=True)

        # Compile 3D scene and render crisp cover_shaded perspective (zero Blender)
        spec = input_data.spec_json if isinstance(input_data.spec_json, dict) else {}
        civil_calc = (input_data.calc_results or {}).get("civil")
        hero_png: bytes | None = None
        scene: dict[str, Any] = {}
        scene_stats: dict[str, int] = {}
        corners: list[tuple[str, float]] = []
        raw_arch = spec.get("architecture_geometry")
        arch_geo_0: dict[str, Any] = raw_arch if isinstance(raw_arch, dict) else {}
        resolved_spec_id = str(
            arch_geo_0.get("spec_id")
            or getattr(input_data, "spec_id", None)
            or spec.get("spec_id")
            or input_data.design_run_id
        )
        from app.services.bim_lapin.preview_renderer import render_scene_preview_png

        try:
            from app.services.bim_lapin.scene_compiler import compile_bim_3d_scene

            scene = compile_bim_3d_scene(
                input_snapshot=spec,
                civil_calc=civil_calc if isinstance(civil_calc, dict) else None,
                design_run_id=str(input_data.design_run_id),
                spec_id=resolved_spec_id,
                project_name=input_data.project_name,
                project_code=input_data.project_code,
            )
            scene_stats = {
                "storeys": len(scene.get("storeys") or []),
                "rooms": len(scene.get("spaces") or []),
                "stairs": len(scene.get("stairs") or []),
            }
            composition = input_data.dxf_composition
            corners = view_angles(scene, composition.site_boundary if composition is not None else None)
            hero_png = render_scene_preview_png(
                scene,
                mode="cover_shaded",
                width=1280,
                height=820,
                azimuth_deg=corners[0][1],
                elevation_deg=26.0,
                supersample=2,
                fit_bounds_m=view_bounds(scene, [corners[0][1]], 26.0),
            )
        except Exception:
            logger.exception("Unable to render the project cover preview")

        # ── PAGE 1: A-00 3D SHADED PROJECT COVER ──────────────────────────
        plan, panel, typo = draw_go_eng_hybrid_sheet_chrome(
            c,
            page_w,
            page_h,
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            drawing_title_th="ปกแบบเบื้องต้น และทัศนียภาพ 3 มิติ",
            drawing_title_en="PROJECT COVER & 3D PERSPECTIVE",
            scale_text="NTS",
            sheet_no="A-00",
            sheet_tag="A3L",
            short_ref=short_audit_ref(audit_tag),
            status_text="PRELIMINARY DESIGN",
            plan_width_ratio=0.73,
        )
        px, py, pw, ph = plan
        sx, sy, sw, sh = panel

        # Leave space for the readable project summary and its printed qualification.
        hero_x = px + 2.0 * mm
        hero_w = pw - 4.0 * mm
        identity_w = hero_w - 13.0 * mm
        given_name = house_style((arch_geo_0.get("pilot_layout") or {}).get("archetype_id")).name_th
        project_text = f"โครงการ: {short_ids(input_data.project_name)}"
        # A name that needs more than two lines steps down one size, so that the picture keeps its room.
        title_size = typo.sheet_title
        title_lines = project_lines(c, given_name or project_text, bold, title_size, identity_w)
        if len(title_lines) > 2:
            title_size = 15.0
            title_lines = project_lines(c, given_name or project_text, bold, title_size, identity_w)
        identity = [(line, title_size, INK_PRIMARY) for line in title_lines]
        for text in (*([project_text] if given_name else []), f"รหัสโครงการ: {short_ids(input_data.project_code)}"):
            identity.extend((line, typo.section_heading, INK_SECONDARY)
                            for line in project_lines(c, text, bold, typo.section_heading, identity_w))
        raw_site = spec.get("site")
        site_cfg: dict[str, Any] = raw_site if isinstance(raw_site, dict) else {}
        province = named_province(site_cfg)
        address = _extract_val(site_cfg.get("address")) or (
            f"{province} (จังหวัดจาก Brief ยังไม่ได้สำรวจที่ดิน)" if province
            else _REFERENCE_PLACE_TH if given_name else "-")
        address_lines = project_lines(c, f"ที่ตั้ง: {address}", reg, typo.body, identity_w)
        address_leading = typo.body * 1.38
        # Its last line keeps the place of a short address. The rows above it move up by the other lines.
        address_extra = address_leading * (len(address_lines) - 1)
        # The rows under the identity start at 59 mm. The card grows by the lines that the identity and address need.
        card_h = 72.0 * mm + address_extra + sum(size * 1.38 for _line, size, _color in identity)
        hero_y = py + card_h + 4.0 * mm
        hero_h = ph - card_h - 6.0 * mm
        if hero_h < 60.0 * mm:
            raise ValueError("Project identity and address leave no room for the cover picture")
        c.saveState()
        c.setFillColor(SURFACE_ZEBRA)
        c.setStrokeColor(BORDER_SUBTLE)
        c.setLineWidth(0.9)
        c.rect(hero_x, hero_y, hero_w, hero_h, fill=1, stroke=1)
        if hero_png is not None:
            reader = _rgb_image_reader(hero_png)
            iw, ih = reader.getSize()
            fit_scale = min((hero_w - 4 * mm) / max(1, iw), (hero_h - 4 * mm) / max(1, ih))
            dw, dh = iw * fit_scale, ih * fit_scale
            c.drawImage(
                reader,
                hero_x + (hero_w - dw) / 2.0,
                hero_y + (hero_h - dh) / 2.0,
                width=dw,
                height=dh,
                preserveAspectRatio=True,
            )
        else:
            c.setFont(bold, 13.0)
            c.setFillColor(INK_MUTED)
            c.drawCentredString(hero_x + hero_w / 2.0, hero_y + hero_h / 2.0, "3D PERSPECTIVE PREVIEW UNAVAILABLE")

        # Subtle caption strip on bottom-left of hero frame
        c.setFillColor(SLATE_HEADER)
        hero_caption = "ภาพจากแบบ 3 มิติของรอบนี้ · สีแทนชนิดวัสดุ"
        caption_w = c.stringWidth(hero_caption, bold, typo.body) + 7.0 * mm
        c.rect(hero_x, hero_y, caption_w, 8.0 * mm, fill=1, stroke=0)
        c.setFont(bold, typo.body)
        c.setFillColor(colors.white)
        c.drawString(hero_x + 3.5 * mm, hero_y + 2.4 * mm, hero_caption)

        # Bottom Project Summary Banner Card
        c.setFillColor(SURFACE_CARD)
        c.setStrokeColor(ACCENT_NAVY)
        c.setLineWidth(1.0)
        c.rect(hero_x, py + 1.0 * mm, hero_w, card_h - 1.0 * mm, fill=1, stroke=1)
        c.setFillColor(ACCENT_NAVY)
        c.rect(hero_x, py + 1.0 * mm, 3.0 * mm, card_h - 1.0 * mm, fill=1, stroke=0)

        raw_prog = spec.get("program")
        program: dict[str, Any] = raw_prog if isinstance(raw_prog, dict) else {}
        arch_geo = arch_geo_0

        floors_n = _extract_val(
            program.get("floor_count") or spec.get("floor_count") or spec.get("floors"),
            scene_stats.get("storeys") or len(arch_geo.get("floors") or []) or 2,
        )
        beds_n = _extract_val(
            program.get("bedroom_count") or spec.get("bedroom_count") or spec.get("bedrooms"),
            sum(1 for r in (arch_geo.get("rooms") or []) if r.get("room_type") == "bedroom") or "-",
        )
        baths_n = _extract_val(
            program.get("bathroom_count") or spec.get("bathroom_count") or spec.get("bathrooms"),
            sum(1 for r in (arch_geo.get("rooms") or []) if r.get("room_type") == "bathroom") or "-",
        )
        land_sqw = _extract_val(site_cfg.get("land_area_sqw") or spec.get("land_area_sqw"), None)
        if land_sqw is None:
            pw_s = _extract_val(site_cfg.get("plot_width_m") or spec.get("plot_width_m"), None)
            pd_s = _extract_val(site_cfg.get("plot_depth_m") or spec.get("plot_depth_m"), None)
            if pw_s and pd_s:
                land_sqw = round(float(pw_s) * float(pd_s) / 4.0, 1)
        land_str = f"{float(land_sqw):g} ตร.ว. ({float(land_sqw) * 4.0:,.0f} ตร.ม.)" if land_sqw else "-"
        roof_th = _cover_roof_label(spec, arch_geo, scene)

        line_top = py + card_h - 5.0 * mm
        for line, size, color in identity:
            c.setFont(bold, size)
            c.setFillColor(color)
            c.drawString(hero_x + 7.5 * mm, line_top - size * 1.05, line)
            line_top -= size * 1.38
        c.setFont(reg, typo.body)
        c.setFillColor(INK_SECONDARY)
        c.drawString(
            hero_x + 7.5 * mm,
            py + 59.0 * mm + address_extra,
            f"จำนวนชั้น: {floors_n} ชั้น   |   {beds_n} ห้องนอน  {baths_n} ห้องน้ำ",
        )
        c.drawString(hero_x + 7.5 * mm, py + 51.5 * mm + address_extra, f"ขนาดที่ดิน: {land_str}{room_area_note(arch_geo)}")
        c.drawString(hero_x + 7.5 * mm, py + 44.0 * mm + address_extra, f"รูปแบบหลังคา: {roof_th}")
        for index, line in enumerate(address_lines):
            c.drawString(hero_x + 7.5 * mm, py + 36.5 * mm + address_extra - address_leading * index, line)
        c.drawString(hero_x + 7.5 * mm, py + 29.0 * mm, f"ผู้รับผิดชอบแบบ: {_UNSIGNED_TH}")

        note_w = hero_w - 12.0 * mm
        note_leading = typo.body * 1.38
        note_lines = simpleSplit(
            "หมายเหตุ: ชุดแบบเบื้องต้น (Preliminary BIM Package) สำหรับตรวจแบบและนำเสนอเจ้าของบ้าน "
            "ต้องผ่านการรับรองโดยสถาปนิกและวิศวกรก่อนก่อสร้างจริง",
            bold, typo.body, note_w - 6.0 * mm,
        )
        note_h = 6.0 * mm + note_leading * len(note_lines)
        c.setFillColor(SURFACE_TINT_AMBER)
        c.rect(hero_x + 7.5 * mm, py + 5.5 * mm, note_w, note_h, fill=1, stroke=0)
        c.setFont(bold, typo.body)
        c.setFillColor(INK_PRIMARY)
        for index, line in enumerate(note_lines):
            c.drawString(hero_x + 10.5 * mm, py + 9.5 * mm + note_leading * (len(note_lines) - index - 1), line)
        c.restoreState()

        # Right panel: what this set holds and what it may be used for
        index_files = input_data.drawing_index_files or (("A-00", "A-00.pdf"),)
        cur_y = draw_go_eng_panel_table(
            c, sx, sy + sh, sw, section_title="หมวดแบบในชุดนี้ (DRAWING SET)",
            headers=("หมวด", "งาน", "ไฟล์"), rows=discipline_rows(index_files), col_ratios=(0.15, 0.53, 0.32),
            typo=typo, min_y=sy + 120 * mm,
        )
        cur_y = draw_go_eng_panel_table(
            c, sx, cur_y - 2 * mm, sw, section_title="สถานะการออกแบบ (ISSUE)",
            headers=("ใช้สำหรับ", "สถานะ"),
            rows=[("ทบทวนแบบเบื้องต้น", "ออกแล้ว"), ("ยื่นขออนุญาต", "ยังไม่ออก"), ("ประกวดราคา", "ยังไม่ออก"),
                  ("ก่อสร้าง", "ห้ามใช้")],
            col_ratios=(0.62, 0.38), typo=typo, min_y=sy + 70 * mm,
        )
        missing = missing_note(index_files)
        draw_go_eng_panel_notes(
            c, sx, cur_y - 2 * mm, sw, section_title="ข้อกำหนดการอ่านแบบ (NOTES)",
            notes=[
                "ใช้หน่วยที่กำกับในแต่ละแผ่น ผังพื้นเป็น มม. ระดับและผังวางอาคารเป็น ม.",
                "ห้ามวัดระยะจากภาพพิมพ์ ให้ยึดตัวเลขในแบบ",
                "แนวเขตและระยะร่นเป็นค่าร่าง ยังไม่มีผลรังวัด",
                "ทุกระบบรอวิศวกรตรวจสอบและลงนาม",
                *([missing] if missing else []),
            ],
            typo=typo, min_y=sy + 4 * mm,
        )

        # The four corners of the house, drawn before the index so that it can count its own sheets.
        views: list[tuple[str, ImageReader]] = []
        if hero_png is not None:
            frame = view_bounds(scene, [bearing for _name, bearing in corners], 30.0)
            try:
                for name, bearing in corners:
                    views.append((name, _rgb_image_reader(render_scene_preview_png(
                        scene, mode="cover_shaded", width=580, height=516, azimuth_deg=bearing, elevation_deg=30.0,
                        supersample=2, fit_bounds_m=frame,
                    ))))
            except Exception:
                logger.exception("Unable to render the views around the house")
                views = []

        # ── PAGE 2: A-01 DRAWING INDEX & SYMBOLS ───────────────────────────
        index_title = "สารบัญรายการแบบ | MASTER DRAWING LIST"
        shown, index_columns = index_layout(index_files)
        sheets = dict(input_data.drawing_index_sheets)

        def index_pages() -> list[Sequence[Sequence[str]]]:
            rows = [[row[at] for at in shown] for row in index_rows(index_files, sheets)]
            return paginate(rows, lambda left: fit_go_eng_panel_table_rows(
                left, width=pw_index - 2.0 * mm, height=ph_index - 4.0 * mm, col_ratios=index_columns, typo=typo,
                section_title=index_title,
            ))

        def open_sheet(number: str, title_th: str, title_en: str, status: str, ratio: float) -> Any:
            c.showPage()
            return draw_go_eng_hybrid_sheet_chrome(
                c, page_w, page_h, project_name=input_data.project_name, project_code=input_data.project_code,
                drawing_title_th=title_th, drawing_title_en=title_en, scale_text="NTS", sheet_no=number, sheet_tag="A3L",
                short_ref=short_audit_ref(audit_tag), status_text=status, plan_width_ratio=ratio,
            )

        index_sheet = ("สารบัญแบบและสัญลักษณ์", "DRAWING INDEX & SYMBOLS", "PRELIMINARY INDEX", 0.64)
        (ix, iy, pw_index, ph_index), (lx, ly, lw2, lh2), typo2 = open_sheet("A-01", *index_sheet)
        sheets["A-00"] = 1 + len(index_pages()) + bool(views)
        pages = index_pages()
        for number, page_rows in enumerate(pages, 1):
            if number > 1:
                open_sheet(f"A-01/{number}", *index_sheet)
            draw_go_eng_panel_table(
                c, ix + 1.0 * mm, iy + ph_index, pw_index - 2.0 * mm, section_title=index_title,
                headers=[INDEX_HEADERS[at] for at in shown], rows=page_rows, require_complete=True,
                col_ratios=index_columns, typo=typo2, min_y=iy + 4 * mm,
            )
            # On the title line of the list, so that no row moves to another sheet.
            draw_workbook_note(c, ix + pw_index - 1.0 * mm, iy + ph_index - typo2.section_heading,
                               [row[-1] for row in page_rows], reg, typo2.min_label)
            # Every index sheet keeps the symbols beside the list.
            c.setFont(bold, typo2.section_heading)
            c.setFillColor(ACCENT_NAVY)
            c.drawString(lx, ly + lh2 - typo2.section_heading, "สัญลักษณ์ที่ใช้ในชุดแบบ (SYMBOLS)")
            draw_symbols(c, lx, ly + lh2 - 8 * mm, lw2, lh2 - 24 * mm, (reg, bold), typo2.min_label)
            c.setFont(reg, typo2.min_label)
            c.setFillColor(INK_SECONDARY)
            c.drawString(lx, ly + 5 * mm, "สัญลักษณ์ไฟฟ้าและท่ออยู่ในแผ่น E3 E4 SLD PIPE-LAYOUT")

        # ── LAST PAGE: A-02 VIEWS FROM THE FOUR CORNERS ────────────────────
        if views:
            (vx, vy, vw, vh), (nx, ny, nw, nh), typo3 = open_sheet(
                "A-02", "มุมมองรอบบ้านสี่ด้าน", "VIEWS FROM FOUR CORNERS", "PRELIMINARY DESIGN", 0.80)
            draw_views(c, (vx + 2 * mm, vy + 1 * mm, vw - 4 * mm, vh - 3 * mm), views, bold, typo3.body)
            draw_go_eng_panel_notes(
                c, nx, ny + nh, nw, section_title="การอ่านภาพ (NOTES)",
                notes=[
                    "ทั้งสี่ภาพใช้แบบจำลองเดียวกับ BIM-MODEL และย่อเท่ากัน",
                    "ซ้ายและขวานับจากถนน มองเข้าหาบ้าน",
                    "สีเป็นตัวแทนชนิดวัสดุ ชื่อและพื้นที่วัสดุอยู่ในรูปด้าน A2",
                    "พื้นสีเขียวเป็นดินสมมติรอบบ้าน ไม่ใช่แนวเขตที่ดิน",
                    "ไม่แสดงรถ ทางรถ รั้ว ต้นไม้ และอาคารข้างเคียง",
                    "ภาพไม่มีมาตราส่วน ห้ามใช้วัดระยะ",
                ],
                typo=typo3, min_y=ny + 4 * mm,
            )

        c.save()
        content = finalize_archival_pdf(buf.getvalue())
        return GeneratorResult(
            document_code=self.document_code(),
            document_name=self.document_name(),
            file_format=self.file_format(),
            content=content,
            file_size_bytes=len(content),
            metadata={
                "audit_tag": audit_tag,
                "convention_version": CONVENTION_VERSION,
                "sheet_size": "A3",
                "sheet_orientation": "landscape",
                "sheet_count": sheets["A-00"],
                "view_corners": [name for name, _image in views],
                "index_sheets": {code: sheets.get(code) for code, _name in index_files},
                "has_3d_cover_render": hero_png is not None,
                "source_status": "preliminary",
                "source_data_contract": {
                    "document_code": self.document_code(),
                    "source_status": "preliminary",
                    "data_present": True,
                    "required_sources": {"drawing_index_rows": len(index_files)},
                },
            },
        )
