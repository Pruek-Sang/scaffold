"""A-00 Project 3D Cover & A-01 Drawing Index / Thai Architectural Symbols Legend Generator (PDF/A-2b)."""

from __future__ import annotations

import io
import logging
from collections import Counter
from typing import Any
from xml.sax.saxutils import escape

from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
from app.services.generators.drawing_conventions import (
    CONVENTION_VERSION,
    build_audit_tag,
)
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    BORDER_LIGHT,
    BORDER_SUBTLE,
    INK_MUTED,
    INK_PRIMARY,
    INK_SECONDARY,
    SLATE_HEADER,
    SURFACE_CARD,
    SURFACE_TINT_AMBER,
    SURFACE_TINT_BLUE,
    SURFACE_ZEBRA,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    fit_go_eng_panel_table_rows,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.platypus import Paragraph

logger = logging.getLogger(__name__)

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
        raw_arch = spec.get("architecture_geometry")
        arch_geo_0: dict[str, Any] = raw_arch if isinstance(raw_arch, dict) else {}
        resolved_spec_id = str(
            arch_geo_0.get("spec_id")
            or getattr(input_data, "spec_id", None)
            or spec.get("spec_id")
            or input_data.design_run_id
        )
        try:
            from app.services.bim_lapin.preview_renderer import render_scene_preview_png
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
            hero_png = render_scene_preview_png(
                scene,
                mode="cover_shaded",
                width=1280,
                height=820,
                azimuth_deg=-42.0,
                elevation_deg=24.0,
                supersample=2,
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
        title_width = hero_w - 13.0 * mm
        title = Paragraph(
            "โครงการ: " + escape(input_data.project_name),
            ParagraphStyle("CoverProjectName", fontName=bold, fontSize=15.0, leading=21.0, wordWrap="CJK", textColor=INK_PRIMARY),
        )
        _, title_h = title.wrap(title_width, ph)
        card_h = 64.0 * mm + max(0.0, title_h - 21.0)
        hero_y = py + card_h + 4.0 * mm
        hero_h = ph - card_h - 6.0 * mm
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
        hero_caption = "3D ARCHITECTURAL PERSPECTIVE (LOD 250)"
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
        raw_site = spec.get("site")
        site_cfg: dict[str, Any] = raw_site if isinstance(raw_site, dict) else {}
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

        title.drawOn(c, hero_x + 7.5 * mm, py + card_h - 5.0 * mm - title_h)
        c.setFont(reg, typo.body)
        c.setFillColor(INK_SECONDARY)
        c.drawString(
            hero_x + 7.5 * mm,
            py + 44.0 * mm,
            f"รหัสโครงการ: {input_data.project_code}   |   จำนวนชั้น: {floors_n} ชั้น   |   {beds_n} ห้องนอน  {baths_n} ห้องน้ำ",
        )
        c.drawString(hero_x + 7.5 * mm, py + 36.5 * mm, f"ขนาดที่ดิน: {land_str}")
        c.drawString(hero_x + 7.5 * mm, py + 29.0 * mm, f"รูปแบบหลังคา: {roof_th}")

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

        # Right panel: Discipline Scope Checklist & BIM Metadata
        index_files = input_data.drawing_index_files or (("A-00", "A-00.pdf"),)
        disc_rows = [(ext.upper(), str(count)) for ext, count in
                     sorted(Counter(name.rsplit(".", 1)[-1] for _, name in index_files).items())]
        cur_y = draw_go_eng_panel_table(
            c,
            sx,
            sy + sh,
            sw,
            section_title="ขอบเขตชุดแบบ (SCOPE)",
            headers=("ประเภทไฟล์", "จำนวนไฟล์"),
            rows=disc_rows,
            col_ratios=(0.65, 0.35),
            typo=typo,
            min_y=sy + 68 * mm,
        )
        draw_go_eng_panel_notes(
            c,
            sx,
            cur_y - 4 * mm,
            sw,
            section_title="ข้อกำหนดการอ่านแบบ (NOTES)",
            notes=[
                "1. หน่วยวัดเป็นมิลลิเมตร (มม.) และระดับความสูงเป็นเมตร (ม.)",
                "2. ห้ามวัดระยะจากภาพพิมพ์ ให้ยึดตัวเลขกำกับมิติในแบบ",
                "3. ระยะร่นอาคารอ้างอิงตามขอบเขตที่ดินในโครงการ",
                "4. แบบทุกระบบเป็นระดับเบื้องต้น รอวิศวกรตรวจสอบและลงนาม",
            ],
            typo=typo,
            min_y=sy + 4 * mm,
        )

        # ── PAGE 2: A-01 DRAWING INDEX & THAI ARCHITECTURAL SYMBOLS LEGEND ─
        index_title = "สารบัญรายการแบบ | MASTER DRAWING LIST"
        index_columns = (0.28, 0.72)
        offset = 0
        index_page = 1
        while offset < len(index_files):
            c.showPage()
            plan2, panel2, typo2 = draw_go_eng_hybrid_sheet_chrome(
                c,
                page_w,
                page_h,
                project_name=input_data.project_name,
                project_code=input_data.project_code,
                drawing_title_th="สารบัญแบบและสัญลักษณ์",
                drawing_title_en="DRAWING INDEX & SYMBOLS",
                scale_text="NTS",
                sheet_no="A-01" if index_page == 1 else f"A-01/{index_page}",
                sheet_tag="A3L",
                short_ref=short_audit_ref(audit_tag),
                status_text="PRELIMINARY INDEX",
                plan_width_ratio=0.60,
            )
            ix, iy, iw2, ih2 = plan2
            lx, ly, lw2, lh2 = panel2
            rows_this_page = fit_go_eng_panel_table_rows(
                index_files[offset:], width=iw2 - 2.0 * mm, height=ih2 - 4.0 * mm,
                col_ratios=index_columns, typo=typo2, section_title=index_title,
            )
            if rows_this_page == 0:
                raise ValueError("A-01 index row cannot fit within the printable area")
            page_rows = index_files[offset:offset + rows_this_page]

            # Left 60%: Complete Drawing Index Table
            draw_go_eng_panel_table(
                c,
                ix + 1.0 * mm,
                iy + ih2,
                iw2 - 2.0 * mm,
                section_title=index_title,
                headers=("รหัสเอกสาร", "ไฟล์เอกสาร (A-01 อยู่ใน A-00)"),
                rows=page_rows,
                require_complete=True,
                col_ratios=index_columns,
                typo=typo2,
                min_y=iy + 4 * mm,
            )

            # Right 40%: Vector-drawn Thai Architectural Symbols Legend
            self._draw_symbols_legend(c, lx, ly, lw2, lh2, reg, bold)
            offset += rows_this_page
            index_page += 1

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
                "sheet_count": index_page,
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

    def _draw_symbols_legend(
        self,
        c: pdf_canvas.Canvas,
        x: float,
        y: float,
        w: float,
        h: float,
        reg: str,
        bold: str,
    ) -> None:
        c.saveState()
        # Section banner
        bh = 9.0 * mm
        top = y + h
        c.setFillColor(SLATE_HEADER)
        c.rect(x, top - bh, w, bh, fill=1, stroke=0)
        c.setFont(bold, 10.0)
        c.setFillColor(colors.white)
        c.drawString(x + 4 * mm, top - bh + 2.8 * mm, "สัญลักษณ์มาตรฐาน | ARCHITECTURAL SYMBOLS")

        items = [
            ("grid", "แกนเสา / กริตไลน์", "Structural Grid Line & Bubble (A, B / 1, 2)"),
            ("door", "สัญลักษณ์ประตู (D01)", "Door Tag — รหัสประตูอ้างอิงตาราง A-11"),
            ("window", "สัญลักษณ์หน้าต่าง (W01)", "Window Tag — รหัสหน้าต่างอ้างอิงตาราง A-11"),
            ("section", "แนวตัดรูปตัด (A-A)", "Section Cut Line & Viewing Direction"),
            ("elev", "ระดับพื้นสำเร็จรูป (FFL)", "Finished Floor Level Datum (+0.00 m)"),
            ("wall_ext", "ผนังก่ออิฐภายนอก", "Exterior Masonry Wall (thickness per plan)"),
            ("wall_int", "ผนังกั้นห้องภายใน", "Interior Partition Wall (thickness per plan)"),
            ("room", "ป้ายชื่อห้องและระดับ", "Room Name / Area / Finish & FFL Stamp"),
        ]
        row_h = min(22.0 * mm, (h - bh - 6 * mm) / len(items))
        cur_top = top - bh - 3 * mm
        sym_w = 24.0 * mm
        for idx, (kind, title_th, desc) in enumerate(items):
            ry = cur_top - row_h
            if idx % 2 == 1:
                c.setFillColor(SURFACE_ZEBRA)
                c.rect(x, ry, w, row_h, fill=1, stroke=0)
            c.setStrokeColor(BORDER_LIGHT)
            c.setLineWidth(0.4)
            c.line(x, ry, x + w, ry)

            # Draw clean vector symbol in left box
            cx_s = x + sym_w / 2.0
            cy_s = ry + row_h / 2.0
            c.saveState()
            if kind == "grid":
                c.setStrokeColor(ACCENT_NAVY)
                c.setLineWidth(0.7)
                c.setDash(3, 2)
                c.line(x + 3 * mm, cy_s, cx_s - 4 * mm, cy_s)
                c.setDash()
                c.setFillColor(colors.white)
                c.circle(cx_s + 2 * mm, cy_s, 4.2 * mm, fill=1, stroke=1)
                c.setFont(bold, 9.0)
                c.setFillColor(ACCENT_NAVY)
                c.drawCentredString(cx_s + 2 * mm, cy_s - 1.4 * mm, "A")
            elif kind == "door":
                c.setStrokeColor(INK_PRIMARY)
                c.setFillColor(SURFACE_TINT_AMBER)
                c.setLineWidth(0.8)
                c.circle(cx_s, cy_s, 4.4 * mm, fill=1, stroke=1)
                c.setFont(bold, 8.2)
                c.setFillColor(INK_PRIMARY)
                c.drawCentredString(cx_s, cy_s - 1.3 * mm, "D01")
            elif kind == "window":
                c.setStrokeColor(ACCENT_NAVY)
                c.setFillColor(SURFACE_TINT_BLUE)
                c.setLineWidth(0.8)
                r = 4.5 * mm
                path = c.beginPath()
                for k_i in range(6):
                    ang = k_i * 3.14159265 / 3.0
                    px_h = cx_s + r * (1.1 if k_i in (0, 3) else 0.95) * __import__("math").cos(ang)
                    py_h = cy_s + r * 0.85 * __import__("math").sin(ang)
                    if k_i == 0:
                        path.moveTo(px_h, py_h)
                    else:
                        path.lineTo(px_h, py_h)
                path.close()
                c.drawPath(path, fill=1, stroke=1)
                c.setFont(bold, 7.6)
                c.setFillColor(INK_PRIMARY)
                c.drawCentredString(cx_s, cy_s - 1.2 * mm, "W01")
            elif kind == "section":
                c.setStrokeColor(ACCENT_NAVY)
                c.setLineWidth(1.2)
                c.line(x + 3 * mm, cy_s, x + sym_w - 3 * mm, cy_s)
                c.setFillColor(ACCENT_NAVY)
                c.circle(x + 6 * mm, cy_s, 3.2 * mm, fill=1, stroke=0)
                c.setFont(bold, 7.8)
                c.setFillColor(colors.white)
                c.drawCentredString(x + 6 * mm, cy_s - 1.1 * mm, "A")
            elif kind == "elev":
                c.setStrokeColor(INK_PRIMARY)
                c.setLineWidth(0.8)
                c.line(x + 4 * mm, cy_s, x + sym_w - 3 * mm, cy_s)
                p = c.beginPath()
                p.moveTo(cx_s - 3 * mm, cy_s + 4 * mm)
                p.lineTo(cx_s + 3 * mm, cy_s + 4 * mm)
                p.lineTo(cx_s, cy_s)
                p.close()
                c.setFillColor(INK_PRIMARY)
                c.drawPath(p, fill=1, stroke=1)
                c.setFont(bold, 7.5)
                c.drawCentredString(cx_s, cy_s - 3.6 * mm, "+0.00")
            elif kind == "wall_ext":
                c.setFillColor(colors.Color(0.22, 0.25, 0.30))
                c.setStrokeColor(INK_PRIMARY)
                c.rect(x + 4 * mm, cy_s - 2.2 * mm, sym_w - 8 * mm, 4.4 * mm, fill=1, stroke=1)
            elif kind == "wall_int":
                c.setFillColor(colors.Color(0.75, 0.78, 0.82))
                c.setStrokeColor(INK_PRIMARY)
                c.rect(x + 4 * mm, cy_s - 1.5 * mm, sym_w - 8 * mm, 3.0 * mm, fill=1, stroke=1)
            else:
                c.setFillColor(colors.white)
                c.setStrokeColor(BORDER_SUBTLE)
                c.rect(x + 3.5 * mm, cy_s - 4.2 * mm, sym_w - 7 * mm, 8.4 * mm, fill=1, stroke=1)
                c.setFont(bold, 6.8)
                c.setFillColor(INK_PRIMARY)
                c.drawCentredString(cx_s, cy_s + 0.8 * mm, "LIVING")
                c.setFont(reg, 6.2)
                c.setFillColor(INK_MUTED)
                c.drawCentredString(cx_s, cy_s - 2.5 * mm, "+0.15 m")
            c.restoreState()

            # Label text
            c.setFont(bold, 9.2)
            c.setFillColor(INK_PRIMARY)
            c.drawString(x + sym_w + 2 * mm, ry + row_h * 0.56, title_th)
            c.setFont(reg, 8.2)
            c.setFillColor(INK_SECONDARY)
            c.drawString(x + sym_w + 2 * mm, ry + row_h * 0.22, desc)
            cur_top = ry
        c.restoreState()
