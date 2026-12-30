"""A-12 3D Cutaway Floor Plans (L1/L2) & 3D Isometric Stair Diagram Generator (PDF/A-2b)."""

from __future__ import annotations

from hashlib import sha256
import io
import math
from typing import Any
import unicodedata

from app.services.generators.arch_3d_section_sheet import (
    draw_section_cut_sheets,
    model_section_cuts,
)
from app.services.generators.base import BaseGenerator, GeneratorInput, GeneratorResult
from app.services.generators.drawing_conventions import (
    CONVENTION_VERSION,
    build_audit_tag,
)
from app.services.generators.pdf_archival import finalize_archival_pdf
from app.services.generators.pdf_design_system import (
    ACCENT_NAVY,
    BORDER_SUBTLE,
    INK_PRIMARY,
    SLATE_HEADER,
    SURFACE_ZEBRA,
    draw_go_eng_hybrid_sheet_chrome,
    draw_go_eng_panel_notes,
    draw_go_eng_panel_table,
    fit_go_eng_panel_table_rows,
    short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from PIL import Image, ImageChops
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase.pdfmetrics import getAscentDescent, getFont, stringWidth
from reportlab.pdfgen import canvas as pdf_canvas
from shapely.geometry import Polygon, box as label_rectangle


def _rgb_reader(png_bytes: bytes, *, crop_out: list[int] | None = None) -> ImageReader:
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    background = Image.new("RGB", img.size, img.getpixel((0, 0)))
    box = ImageChops.difference(img, background).getbbox()
    if box:
        margin = round(min(img.size) * 0.025)
        bounds = (max(0, box[0] - margin), max(0, box[1] - margin),
                  min(img.width, box[2] + margin), min(img.height, box[3] + margin))
        img = img.crop(bounds)
    else:
        bounds = (0, 0, img.width, img.height)
    if crop_out is not None:
        crop_out[:] = bounds
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=93, optimize=True)
    out.seek(0)
    return ImageReader(out)


def _project_cutaway_point(
    point: tuple[float, float, float], projection: dict[str, Any],
    crop: list[int], origin: tuple[float, float], factor: float,
) -> tuple[float, float]:
    """Map the actual renderer's output pixels through crop and PDF placement."""
    rel = [value - centre for value, centre in zip(point, projection["center"], strict=True)]
    u = projection["cx"] + projection["scale"] * sum(a * b for a, b in zip(rel, projection["right"], strict=True))
    v = projection["cy"] - projection["scale"] * sum(a * b for a, b in zip(rel, projection["up"], strict=True))
    return origin[0] + (u - crop[0]) * factor, origin[1] + (crop[3] - v) * factor


def _label_pixels_clear(mask: Image.Image, bounds: tuple[float, float, float, float],
                        crop: list[int], origin: tuple[float, float], factor: float) -> bool:
    left, bottom, right, top = bounds
    x0 = math.floor((left - origin[0]) / factor + crop[0])
    x1 = math.ceil((right - origin[0]) / factor + crop[0])
    y0 = math.floor(crop[3] - (top - origin[1]) / factor)
    y1 = math.ceil(crop[3] - (bottom - origin[1]) / factor)
    if not (crop[0] <= x0 < x1 <= crop[2] and crop[1] <= y0 < y1 <= crop[3]):
        return False
    return mask.crop((x0, y0, x1, y1)).getextrema() == (255, 255)


def _cutaway_caption(
    spec: dict[str, Any], storey: dict[str, Any], cut_z: float,
) -> str:
    """Only publish absolute levels backed by the same frozen floor as the scene."""
    arch = spec.get("architecture_geometry") or spec.get("_architecture_geometry_snapshot")
    floors = (arch.get("floors") or []) if isinstance(arch, dict) else []
    matches = [
        floor for floor in floors
        if floor.get("id") is not None and str(floor["id"]) == storey.get("id")
        and int(floor["floor_number"]) == storey["floor_number"]
    ]
    elevation = float(storey["elevation_m"])
    height = cut_z - elevation
    relative = f"ตัดสูง {height:.2f} ม. จาก FFL"
    source = matches[0].get("level_z_m") if len(matches) == 1 else None
    if source is None or not math.isfinite(elevation) or round(float(source), 4) != elevation:
        return f"{relative} | ไม่มีระดับ FFL ยืนยัน"

    def level(value: float) -> str:
        whole, fraction = f"{value:+.4f}".split(".")
        return whole + "." + fraction.rstrip("0").ljust(2, "0")

    return f"FFL {level(elevation)} ม. | {relative} | ระดับตัด {level(cut_z)} ม."


def _label_box(
    room: Polygon, mask: Image.Image, crop: list[int], origin: tuple[float, float],
    factor: float, width: float, height: float, occupied: list[Polygon],
) -> Polygon | None:
    """Try the interior point, then nearby measured boxes in the same projected room."""
    if room.is_empty or not room.is_valid or min(width, height, factor) <= 0:
        return None
    half_w, half_h = width / 2, height / 2
    x0, y0, x1, y1 = room.bounds
    left = max(x0, origin[0]) + half_w
    right = min(x1, origin[0] + (crop[2] - crop[0]) * factor) - half_w
    bottom = max(y0, origin[1]) + half_h
    top = min(y1, origin[1] + (crop[3] - crop[1]) * factor) - half_h
    if left > right or bottom > top:
        return None
    anchor = room.representative_point()
    # Derive the grid from label size and image resolution, never from a house type.
    nx = max(1, math.ceil((right - left) / max(factor, width / 4)))
    ny = max(1, math.ceil((top - bottom) / max(factor, height / 4)))
    ax, ay = anchor.x, anchor.y
    candidates = [
        (left + (right - left) * i / nx, bottom + (top - bottom) * j / ny)
        for i in range(nx + 1) for j in range(ny + 1)
    ]
    candidates.sort(key=lambda p: (p[0] - ax) ** 2 + (p[1] - ay) ** 2)
    for x, y in [(ax, ay), *candidates]:
        bounds = (x - half_w, y - half_h, x + half_w, y + half_h)
        if not _label_pixels_clear(mask, bounds, crop, origin, factor):
            continue
        rect = label_rectangle(*bounds)
        if room.covers(rect) and not any(rect.intersects(other) for other in occupied):
            return rect
    return None


def _wrap_room_name(name: str, font: str, size: float, available: float) -> str:
    """Break overlong runs only, keeping Thai vowel and tone marks with their base."""
    lines: list[str] = []
    for line in simpleSplit(name, font, size, available):
        if stringWidth(line, font, size) <= available:
            lines.append(line)
            continue
        clusters: list[str] = []
        for char in line:
            if clusters and unicodedata.category(char).startswith("M"):
                clusters[-1] += char
            else:
                clusters.append(char)
        run = ""
        for cluster in clusters:
            if run and stringWidth(run + cluster, font, size) > available:
                lines.append(run)
                run = ""
            run += cluster
        lines.append(run)
    return "\n".join(lines)


def _room_inventory(
    spaces: list[dict[str, Any]], placed: set[tuple[str, str]],
) -> tuple[list[tuple[str, str, str]], list[tuple[str, str, str]]]:
    missing: list[tuple[str, str, str]] = []
    labelled: list[tuple[str, str, str]] = []
    for space in sorted(spaces, key=lambda sp: (int(sp["floor_number"]), str(sp["code"]))):
        key = (str(space["floor_id"]), str(space["id"]))
        rows = labelled if key in placed else missing
        rows.append((
            f"F{space['floor_number']}", str(space["name"]), f"{float(space['area_sqm']):.1f} ตร.ม.",
        ))
    return missing, labelled


class Arch3DSheetsGenerator(BaseGenerator):
    """Generate A-12 3D Cutaway Floor Plans (L1/L2) + 3D Isometric Stair Diagram in technical hidden-line mode."""

    def document_code(self) -> str:
        return "A-12"

    def document_name(self) -> str:
        return "ภาพตัดผัง 3 มิติ และแบบขยายบันได 3 มิติ (3D Cutaway & Stair Diagram)"

    def file_format(self) -> str:
        return "pdf"

    async def generate(self, input_data: GeneratorInput) -> GeneratorResult:
        audit_tag = build_audit_tag(
            input_data.project_code,
            input_data.spec_version,
            input_data.design_run_id,
            input_data.export_id,
        )
        spec = input_data.spec_json if isinstance(input_data.spec_json, dict) else {}
        civil_calc = (input_data.calc_results or {}).get("civil")
        from app.services.bim_lapin.preview_renderer import COORDINATION_VIEWS, render_sanitary_plan, render_scene_preview_png
        from app.services.bim_lapin.scene_compiler import compile_bim_3d_scene, coordination_layers
        from app.services.electrical_route_review import conduit_axes

        raw_arch = spec.get("architecture_geometry")
        arch_geo_0: dict[str, Any] = raw_arch if isinstance(raw_arch, dict) else {}
        resolved_spec_id = str(
            arch_geo_0.get("spec_id")
            or getattr(input_data, "spec_id", None)
            or spec.get("spec_id")
            or input_data.design_run_id
        )
        if input_data.spec_id and str(input_data.spec_id) != resolved_spec_id:
            raise ValueError("A-12 source spec mismatch")
        for key, expected in (("project_id", input_data.project_id), ("design_run_id", input_data.design_run_id)):
            if arch_geo_0.get(key) is not None and str(arch_geo_0[key]) != str(expected):
                raise ValueError(f"A-12 source {key} mismatch")
        electrical = (input_data.calc_results or {}).get("electrical") or {}
        scene = compile_bim_3d_scene(
            electrical_devices=electrical.get("coordination_devices"),
            electrical_routes=conduit_axes(electrical),
            sanitary_calc=(input_data.calc_results or {}).get("sanitary"),
            sanitary_routes=((input_data.house_ledger or {}).get("sanitary") or {}).get("pipe_routes"),
            input_snapshot=spec,
            civil_calc=civil_calc if isinstance(civil_calc, dict) else None,
            design_run_id=str(input_data.design_run_id),
            spec_id=resolved_spec_id,
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            cooling=((input_data.calc_results or {}).get("hvac") or {}).get("split_layout"),
            communication=electrical.get("communication_layout"),
        )

        storeys = sorted(scene.get("storeys") or [], key=lambda s: int(s.get("floor_number") or 1))
        stairs = scene.get("stairs") or []
        page_size = landscape(A3)
        page_w, page_h = page_size
        buf = io.BytesIO()
        c = pdf_canvas.Canvas(buf, pagesize=page_size)
        c.setTitle(f"A-12 3D Cutaway Floor Plans & Stair Diagram - {input_data.project_code}")
        c.setAuthor("SCAFFOLD")
        c.setCreator("SCAFFOLD")
        c.setSubject(f"{CONVENTION_VERSION} {audit_tag}")
        bold = get_pdf_font_name(bold=True)
        reg = get_pdf_font_name(bold=False)

        # ── PAGE 1: 3D CUTAWAY FLOOR PLANS (L1 / L2) ──────────────────────
        plan, panel, typo = draw_go_eng_hybrid_sheet_chrome(
            c,
            page_w,
            page_h,
            project_name=input_data.project_name,
            project_code=input_data.project_code,
            drawing_title_th="ภาพตัดผังพื้น 3 มิติ (3D ISOMETRIC CUTAWAY PLANS)",
            drawing_title_en="3D CUTAWAY FLOOR PLANS",
            scale_text="NTS",
            sheet_no="A-12/1",
            sheet_tag="A3L",
            short_ref=short_audit_ref(audit_tag),
            status_text="PRELIMINARY 3D",
            plan_width_ratio=0.76,
        )
        px, py, pw, ph = plan
        sx, sy, sw, sh = panel

        cut_storeys: list[dict[str, Any]] = storeys[:2]
        if not cut_storeys:
            raise ValueError("A-12 cutaway requires a source storey")
        n_views = len(cut_storeys)
        gap = 4.0 * mm
        cell_w = (pw - gap * (n_views - 1)) / n_views

        placed_rooms: set[tuple[str, str]] = set()
        for idx, st in enumerate(cut_storeys):
            fl_n = int(st["floor_number"])
            elev = float(st["elevation_m"])
            cut_z = elev + 1.45
            # Keep the selected storey's structure and cut incoming stair
            # geometry at its finished floor so it cannot hang below the view.
            fl_scene: dict[str, Any] = {
                **scene,
                "walls": [w for w in scene.get("walls") or [] if int(w.get("floor_number") or 1) == fl_n],
                "openings": [o for o in scene.get("openings") or [] if int(o.get("floor_number") or 1) == fl_n],
                "columns": [col for col in scene.get("columns") or [] if int(col.get("floor_number") or 1) == fl_n],
                "slabs": [sl for sl in scene.get("slabs") or [] if int(sl.get("floor_number") or 1) == fl_n],
                "furniture": [fn for fn in scene.get("furniture") or [] if int(fn.get("floor_number") or 1) == fl_n],
                "entry_porch": [pr for pr in scene.get("entry_porch") or [] if fl_n == 1],
                "storey_trim_bands": [],
            }
            projection: dict[str, Any] = {}
            png = render_scene_preview_png(
                fl_scene,
                projection_out=projection,
                mode="technical_hidden_line",
                width=960 if n_views == 2 else 1280,
                height=820,
                azimuth_deg=-40.0,
                elevation_deg=35.0,
                cut_z_m=cut_z,
                stair_min_z_m=elev if idx else None,
                show_roof=False,
                show_site=False,
                supersample=2,
            )
            vx = px + idx * (cell_w + gap)
            c.saveState()
            c.setFillColor(colors.white)
            c.setStrokeColor(BORDER_SUBTLE)
            c.setLineWidth(0.8)
            c.rect(vx, py, cell_w, ph, fill=1, stroke=1)
            crop: list[int] = []
            reader = _rgb_reader(png, crop_out=crop)
            iw, ih = reader.getSize()
            bar_h = 16.0 * mm
            avail_h = ph - bar_h - 4 * mm
            f_sc = min((cell_w - 4 * mm) / max(1, iw), avail_h / max(1, ih))
            dw, dh = iw * f_sc, ih * f_sc
            image_origin = (vx + (cell_w - dw) / 2.0, py + bar_h + (avail_h - dh) / 2.0)
            c.drawImage(
                reader,
                *image_origin,
                width=dw,
                height=dh,
                preserveAspectRatio=True,
            )
            # A label may cover only a visible slab inside this projected source room.
            occupied: list[Polygon] = []
            mask = projection.get("label_safe")
            if isinstance(mask, Image.Image):
                size = typo.min_label
                ascent, descent = getAscentDescent(bold, size)
                # Include Thai marks above/below the baseline and a clear margin.
                face_box = getattr(getFont(bold).face, "bbox", None)
                if face_box is not None:
                    ascent = max(ascent, face_box[3] * size / 1000)
                    descent = min(descent, face_box[1] * size / 1000)
                padding = size * 0.25
                height = ascent - descent + 2 * padding
                c.setFont(bold, size)
                c.setFillColor(INK_PRIMARY)
                for space in scene.get("spaces") or []:
                    if space.get("floor_number") != fl_n or space.get("floor_id") != st["id"]:
                        continue
                    name = str(space.get("name") or "")
                    if not name.strip() or space.get("z_bottom_m") != elev:
                        continue
                    polygon = Polygon([
                        _project_cutaway_point(
                            (float(x), float(y), elev), projection, crop, image_origin, f_sc,
                        )
                        for x, y in space["polygon_m"]
                    ])
                    rect = _label_box(
                        polygon, mask, crop, image_origin, f_sc,
                        c.stringWidth(name, bold, size) + 2 * padding, height, occupied,
                    )
                    if rect is None:
                        continue
                    left, bottom, right, _ = rect.bounds
                    c.drawCentredString((left + right) / 2, bottom + padding - descent, name)
                    occupied.append(rect)
                    placed_rooms.add((str(space["floor_id"]), str(space["id"])))
            c.setFillColor(SLATE_HEADER)
            c.rect(vx, py, cell_w, bar_h, fill=1, stroke=0)
            c.setFont(bold, typo.body)
            c.setFillColor(colors.white)
            c.drawString(
                vx + 3.5 * mm,
                py + 9.0 * mm,
                f"ภาพตัด 3 มิติ ชั้น {fl_n} (3D CUTAWAY FLOOR {fl_n})",
            )
            c.drawString(vx + 3.5 * mm, py + 3.0 * mm, _cutaway_caption(spec, st, cut_z))
            c.restoreState()

        # Give rooms without an on-image label first claim on the panel.
        missing, labelled = _room_inventory(scene.get("spaces") or [], placed_rooms)
        ratios = (0.14, 0.58, 0.28)
        cur_y = sy + sh
        min_y = sy + 52 * mm
        sections = [
            ("ห้องที่ไม่ได้วางป้ายบนภาพ", missing),
            ("พื้นที่ห้องรายชั้น (ROOMS)", labelled),
        ]
        overflow = 0
        name_width = sw * ratios[1] / sum(ratios) - 6.0
        for title, group in sections:
            if not group:
                continue
            room_rows = [
                (floor, _wrap_room_name(name, reg, max(typo.body, typo.min_label), name_width), area)
                for floor, name, area in group
            ]
            count = fit_go_eng_panel_table_rows(
                room_rows, width=sw, height=cur_y - min_y, col_ratios=ratios,
                typo=typo, section_title=title,
            )
            overflow += len(room_rows) - count
            if count:
                cur_y = draw_go_eng_panel_table(
                    c, sx, cur_y, sw, section_title=title,
                    headers=("ชั้น", "ชื่อห้อง", "พื้นที่"), rows=room_rows[:count],
                    col_ratios=ratios, typo=typo, min_y=min_y, require_complete=True,
                ) - 2 * mm
        draw_go_eng_panel_notes(
            c,
            sx,
            cur_y - 3 * mm,
            sw,
            section_title="หมายเหตุภาพตัด 3 มิติ (NOTES)",
            notes=[
                *([f"ตารางแสดงไม่ครบ {overflow} รายการ โปรดตรวจแปลนพื้น"] if overflow else []),
                "แสดงมุมมอง Isometric ตัดระดับ +1.45 ม. จากระดับพื้นแต่ละชั้น",
                *(
                    ["ช่วงบันไดใต้พื้นชั้นบนดูได้จากรูปบันไดเต็ม A-12/2"]
                    if stairs and n_views > 1 else []
                ),
                "เฟอร์นิเจอร์เป็นแนวทางจัดวางพื้นที่ (ไม่รวมในรายการ BOQ)",
                "ระยะก่อสร้างให้ยึดถือจากแบบแปลนพื้น FLR-PLAN และ CAD DXF",
            ],
            typo=typo,
            min_y=sy + 4 * mm,
        )

        page_count = 1
        # ── PAGE 2: 3D ISOMETRIC STAIR DIAGRAM (when stairs exist) ────────
        if stairs:
            page_count = 2
            c.showPage()
            plan_s, panel_s, typo_s = draw_go_eng_hybrid_sheet_chrome(
                c,
                page_w,
                page_h,
                project_name=input_data.project_name,
                project_code=input_data.project_code,
                drawing_title_th="แบบขยายบันได 3 มิติ และระดับขั้นบันได",
                drawing_title_en="3D ISOMETRIC STAIR DIAGRAM",
                scale_text="NTS",
                sheet_no="A-12/2",
                sheet_tag="A3L",
                short_ref=short_audit_ref(audit_tag),
                status_text="PRELIMINARY STAIR",
                plan_width_ratio=0.70,
            )
            psx, psy, psw, psh = plan_s
            ssx, ssy, ssw, ssh = panel_s

            stair = stairs[0]
            first_flight: dict[str, Any] = next(iter(stair.get("flights") or ()), {})
            run = (first_flight.get("waist") or {}).get("run_dir_xy")
            # Look from the turn landing toward both flights. A fixed compass
            # angle can put one flight directly behind the other.
            azimuth = 141.0 + math.degrees(math.atan2(run[1], run[0])) - 90.0 if run else -38.0
            stair_png = render_scene_preview_png(
                scene,
                mode="technical_hidden_line",
                width=1200,
                height=860,
                azimuth_deg=azimuth,
                elevation_deg=26.0,
                only_stairs=True,
                show_roof=False,
                show_site=False,
                supersample=2,
            )
            from app.services.stair_surface_source import validate_stair_surfaces

            geometry = arch_geo_0.get("ancillary_geometry") or {}
            shaft_sources = (input_data.dxf_composition.stair_sources
                             if input_data.dxf_composition is not None else ())
            shaft = next((row for row in shaft_sources if str(row.get("id")) == stair["id"]), None)
            if shaft is None:
                raw_shaft = next((row for row in geometry.get("stair_shafts", ())
                                  if str(row.get("id")) == stair["id"]), None)
                if raw_shaft is not None:
                    shaft = {**raw_shaft, **{
                        f"{key}_mm": float(raw_shaft[f"{key}_m"]) * 1000
                        for key in ("x", "y", "width", "length")
                    }}
            levels = {row["floor_number"]: float(row["elevation_m"]) * 1000 for row in storeys}
            floor_no = stair["floor_number"]
            source_payload = ((shaft.get("properties") or {}).get("stair_geometry") if shaft else None)
            stair_source = None
            # Older scene-only flights can still be shown, but carry no verified stair schedule.
            if shaft is not None and source_payload is not None and (
                not isinstance(source_payload, dict) or source_payload.get("schema") is not None
            ):
                stair_source = validate_stair_surfaces(
                    shaft, bottom_level_mm=levels.get(floor_no), top_level_mm=levels.get(floor_no + 1),
                )
            stair_specs = [("รหัสบันได", str(stair["name"]))]
            stair_summary = "บันไดตามแบบเบื้องต้น · รอยืนยันข้อมูลลูกตั้งและระยะเหนือศีรษะ"
            if stair_source is not None:
                bottom_mm = float(stair_source["bottom_level_mm"])
                top_mm = float(stair_source["top_level_mm"])
                flights = stair_source["flights"]
                tread_count = sum(len(flight["treads"]) for flight in flights)
                riser_count = int(stair_source["riser_count"])
                landing_levels = ", ".join(
                    f"{float(landing['level_mm']) / 1000:+.2f} ม."
                    for landing in stair_source["landings"] if landing["role"] == "intermediate"
                )
                from app.services.hip_preliminary import read_stair_clearance

                headroom = read_stair_clearance(spec, input_data.design_run_id) or stair_source.get("headroom") or {}
                if headroom.get("shaft_id") and (headroom["shaft_id"] != stair["id"]
                        or headroom["geometry_sha256"] != stair_source["geometry_sha256"]):
                    raise ValueError("A-12 stair headroom source mismatch")
                measured_mm = headroom.get("measured_mm")
                headroom_text = ("รอวัดจากพื้น คาน และหลังคา" if measured_mm is None
                                 else f"{float(measured_mm):.1f} มม. · {headroom['status']}")
                stair_summary = (
                    f"{len(flights)} ช่วง · {riser_count} ลูกตั้ง / {tread_count} ลูกนอน"
                    f"   |   พื้นล่าง {bottom_mm / 1000:+.2f} ม. → พื้นบน {top_mm / 1000:+.2f} ม."
                )
                if headroom.get("shaft_id"):
                    stair_summary += " · ระยะดิ่งตามแบบเบื้องต้น ไม่รวมงานระบบ"
                stair_specs.extend([
                    ("ความสูงระหว่างชั้น", f"{(top_mm - bottom_mm) / 1000:.2f} ม."),
                    ("ขนาดลูกตั้ง (Riser)", f"{float(stair_source['rise_mm']):.2f} มม."),
                    ("ขนาดลูกนอน (Tread)", f"{float(stair_source['net_going_mm']):.1f} มม."),
                    ("ระดับชานพักกลาง", landing_levels or "—"),
                    ("ระยะดิ่งศีรษะ", headroom_text),
                ])
                if stair_source["profile"].get("guard_intrusion_allowance_mm"):
                    stair_specs.append(("ช่องเดินสุทธิในแบบ",
                                        f"{float(stair_source['profile']['clear_width_mm']):g} มม."))
            else:
                stair_specs.append(("แหล่งข้อมูล", "รอยืนยันข้อมูลบันไดจาก Run"))
            summary_lines = simpleSplit(stair_summary, bold, typo_s.body, psw - 10 * mm)
            leading = typo_s.body * 1.45
            summary_h = 6 * mm + leading * len(summary_lines)
            image_y = psy + summary_h + 4 * mm
            image_h = psh - summary_h - 8 * mm
            c.saveState()
            c.setFillColor(colors.white)
            c.setStrokeColor(BORDER_SUBTLE)
            c.setLineWidth(0.8)
            c.rect(psx, psy, psw, psh, fill=1, stroke=1)
            reader_s = _rgb_reader(stair_png)
            iw, ih = reader_s.getSize()
            f_sc = min((psw - 8 * mm) / max(1, iw), image_h / max(1, ih))
            dw, dh = iw * f_sc, ih * f_sc
            c.drawImage(
                reader_s,
                psx + (psw - dw) / 2.0,
                image_y + (image_h - dh) / 2.0,
                width=dw,
                height=dh,
                preserveAspectRatio=True,
            )
            c.setFillColor(SURFACE_ZEBRA)
            c.setStrokeColor(ACCENT_NAVY)
            c.setLineWidth(0.7)
            c.rect(psx + 2 * mm, psy + 2 * mm, psw - 4 * mm, summary_h, fill=1, stroke=1)
            c.setFont(bold, typo_s.body)
            c.setFillColor(INK_PRIMARY)
            for index, line in enumerate(summary_lines):
                c.drawString(psx + 5 * mm, psy + 5.0 * mm + (len(summary_lines) - index - 1) * leading, line)
            c.restoreState()

            cur_sy = draw_go_eng_panel_table(
                c,
                ssx,
                ssy + ssh,
                ssw,
                section_title="ข้อมูลจำเพาะบันได (STAIR SPEC)",
                headers=("รายการ", "ค่าตามแบบเบื้องต้น"),
                rows=stair_specs,
                col_ratios=(0.44, 0.56),
                typo=typo_s,
                min_y=ssy + 52 * mm,
            )
            draw_go_eng_panel_notes(
                c,
                ssx,
                cur_sy - 3 * mm,
                ssw,
                section_title="ข้อกำหนดงานบันได (NOTES)",
                notes=[
                    "1. คานรับชานพักและเหล็กเสริม ให้เป็นไปตามแบบวิศวกรรมโครงสร้าง",
                    "2. ยืนยันผิวกันลื่น และรายละเอียดจมูกบันได ตามแบบวัสดุที่อนุมัติ",
                    "3. ยืนยันความสูงราว ระยะช่องลูกกรง และรายละเอียดฐานยึดก่อนก่อสร้าง",
                ],
                typo=typo_s,
                min_y=ssy + 4 * mm,
            )
            _ = reg

        layers = coordination_layers(scene)
        missing_height = sum(d["z_m"] is None for k in ("power", "lighting") for d in layers[k])
        counts = {
            "foundations": len(scene["foundations"]), "piles": len(scene.get("piles") or []),
            "fixtures": len(layers["fixtures"]),
            "pipes_xyz": len(layers["xyz"]), "pipes_xy": len(layers["xy"]),
            "missing_z": layers["missing_z"], "schematic": len(layers["schematic_ids"]),
            "power": len(layers["power"]), "lighting": len(layers["lighting"]), "missing_height": missing_height,
        }

        def view_box(rect: tuple[float, float, float, float], title: str, png: bytes) -> None:
            x, y, w, h = rect
            c.saveState()
            c.setStrokeColor(BORDER_SUBTLE)
            c.rect(x, y, w, h)
            c.setFillColor(ACCENT_NAVY)
            c.setFont(bold, 12)
            c.drawString(x+4*mm, y+h-7*mm, title)
            c.drawImage(ImageReader(io.BytesIO(png)), x+2*mm, y+2*mm, width=w-4*mm,
                        height=h-13*mm, preserveAspectRatio=True, anchor="c")
            c.restoreState()

        def render(view: str, *, isolated: bool = False) -> bytes:
            selected = scene
            if isolated:
                selected = {**scene, **{k: [] for k in scene if isinstance(scene[k], list)
                                and k not in ("storeys", "foundations", "pedestals", "beams", "piles")}}
                selected["beams"] = [b for b in scene["beams"] if b["top_z_m"] < storeys[0]["elevation_m"]]
            angle = 34 if isolated or view != "subgrade" else 18
            if isolated and scene.get("piles"):
                angle = -38  # The underside reveals piles hidden by their caps in the first view.
            return render_scene_preview_png(
                selected, mode="technical_hidden_line", width=1240, height=1120,
                elevation_deg=angle,
                coordination_view=view, show_site=False, show_roof=view == "subgrade" and not isolated,
                supersample=1,
            )

        for number, th, en in (
            (3, "อาคารและฐานรากใต้ดิน", "ARCHITECTURE AND SUBGRADE"),
            (4, "ประสานงานระบบสุขาภิบาล", "SANITARY X-RAY"),
            (5, "ประสานงานไฟฟ้ากำลัง และแสงสว่าง", "ELECTRICAL X-RAY"),
        ):
            c.showPage()
            page_count += 1
            box, side, style = draw_go_eng_hybrid_sheet_chrome(
                c, page_w, page_h, project_name=input_data.project_name, project_code=input_data.project_code,
                drawing_title_th=th, drawing_title_en=en, scale_text="NTS", sheet_no=f"A-12/{number}",
                sheet_tag="A3L", short_ref=short_audit_ref(audit_tag), status_text="PRELIMINARY 3D",
                plan_width_ratio=.76,
            )
            x, y, w, h = box
            sx, sy, sw, sh = side
            gap = 3 * mm
            left = (w-gap) * (.52 if number == 3 else .56)
            x2, right = x+left+gap, w-left-gap
            if number == 3:
                view_box((x, y, left, h), "01   อาคารและฐานราก  /  ARCH + SUBGRADE", render("subgrade"))
                view_box((x2, y, right, h), "โครงสร้างใต้พื้น  /  BELOW FLOOR",
                         render("subgrade", isolated=True))
                rows = [("ฐานราก", str(counts["foundations"])), ("ตอม่อ", str(len(scene["pedestals"])))]
                piles = scene.get("piles") or []
                if piles:
                    rows.append(("เสาเข็ม", str(counts["piles"])))
                notes = ["สีฟ้าเข้มแสดงฐานรากและตอม่อ สีฟ้าอ่อนแสดงคานคอดินตามแบบร่าง",
                         "ภาพขวาซ่อนงานเหนือพื้น เพื่อให้เห็นตำแหน่งฐานราก",
                         "ตรวจรายงานดิน ระดับ และแบบโครงสร้างที่อนุมัติก่อนก่อสร้าง"]
                if piles:
                    notes[1] = "ภาพขวามองจากใต้ฐานราก สีน้ำเงินแสดงเสาเข็ม"
                if any(p.get("length_requires_geotechnical_input") for p in piles):
                    notes.append("เข็มที่ยังไม่มีผลสำรวจดินแสดงเฉพาะหัวเข็ม ห้ามวัดความยาวจากภาพ")
            elif number == 4:
                site = layers.get("site_routes", [])
                view_box((x, y, left, h), f"02   SANITARY   /   XYZ {counts['pipes_xyz']}   •   MISSING Z {counts['missing_z']}",
                         render("sanitary"))
                step = (h+gap)/len(storeys)
                for ix, st in enumerate(storeys):
                    labels = []
                    for key, label in (("xyz", "PLAN FROM XYZ"), ("xy", "XY ONLY")):
                        count = sum(p["floor_id"] == st["id"] for p in layers[key])
                        if count:
                            labels.append(f"{label} {count}")
                    if site and ix == 0:
                        labels.append(f"SITE {len(site)}")
                    view_box((x2, y+h-step*(ix+1)+gap, right, step-gap),
                             f"ชั้น {st['floor_number']}   /   " + "   •   ".join(labels or ["ตำแหน่งสุขภัณฑ์"]),
                             render_sanitary_plan(scene, st["id"], 960, 880))
                rows = [("แนวท่อ XYZ", str(counts["pipes_xyz"])), ("แนวที่มีเฉพาะ XY", str(counts["pipes_xy"])),
                        ("จุดขาดระดับ Z", str(counts["missing_z"])), ("แนวสัญลักษณ์", str(counts["schematic"])),
                        ("สุขภัณฑ์ในผัง", str(counts["fixtures"]))]
                notes = ["ภาพซ้ายแสดงเฉพาะท่อที่มีระดับครบ หากไม่มีจะเห็นเฉพาะอาคาร",
                         "ภาพขวาเป็นผัง XY วงกลมคือสุขภัณฑ์ ฟ้าคือน้ำดี เขียวคือน้ำทิ้ง น้ำตาลคือท่ออากาศ",
                         ("เส้นประยังขาดระดับ ใช้ตรวจชนหรือความลาดไม่ได้" if counts["pipes_xy"]
                          else "เส้นทึบฉายจากแนว XYZ ระยะตามผังไม่รวมความสูง")]
                if site:
                    scope = "ท่อนอกบ้านบางส่วน" if layers["site_status"] == "PARTIAL" else "ท่อนอกบ้านเบื้องต้น"
                    notes[0] = f"{scope} ดูจุดต่อและระดับใน PIPE-LAYOUT ไม่รวมในราคาซื้อ"
            else:
                view_box((x, y, left, h), "05   ไฟฟ้ารวม  /  COMBINED", render("combined"))
                half = (h-gap)/2
                view_box((x2, y+half+gap, right, half), "03   ไฟฟ้ากำลัง  /  POWER", render("power"))
                view_box((x2, y, right, half), "04   แสงสว่าง  /  LIGHTING", render("lighting"))
                rows = [("กำลังทั้งหมด", str(counts["power"])), ("แสงสว่างและสวิตช์", str(counts["lighting"])),
                        ("รอความสูงติดตั้ง", str(missing_height))]
                notes = ["สี่เหลี่ยมแดงคือไฟฟ้ากำลัง วงกลมเหลืองคือโคมและสวิตช์",
                         "แสดงเฉพาะจุดที่มีความสูงติดตั้ง บวกกับระดับพื้นของชั้นนั้น",
                         "สัญลักษณ์ใช้ชี้ตำแหน่งอุปกรณ์ ไม่แสดงขนาดตัวเครื่องหรือแนวสาย"]
                conduits = layers.get("conduits") or []
                if conduits:
                    rows.append(("วงจรที่แสดงแนวท่อ", str(len({row["circuit_id"] for row in conduits}))))
                    notes[2] = "สัญลักษณ์ใช้ชี้ตำแหน่งอุปกรณ์ ไม่แสดงขนาดตัวเครื่อง"
                    notes.append("เส้นแดงและเส้นน้ำตาลคือแกนท่อร้อยสายร่างจาก LP-1 ดูรหัสกล่องและระยะใน E4")
            cursor = draw_go_eng_panel_table(
                c, sx, sy+sh, sw, section_title="ข้อมูลจากแบบร่าง", headers=("รายการ", "จำนวน"),
                rows=rows, col_ratios=(.71, .29), typo=style, min_y=sy+55*mm,
            )
            draw_go_eng_panel_notes(c, sx, cursor-4*mm, sw, section_title="การอ่านภาพ", notes=notes,
                                    typo=style, min_y=sy+4*mm)

        # ── LAST PAGES: 3D cut on each section line of A6 ─────────────────
        ancillary = arch_geo_0.get("ancillary_geometry") or {}

        def open_sheet(number: int, th: str, en: str) -> tuple[Any, Any, Any]:
            c.showPage()
            return draw_go_eng_hybrid_sheet_chrome(
                c, page_w, page_h, project_name=input_data.project_name, project_code=input_data.project_code,
                drawing_title_th=th, drawing_title_en=en, scale_text="NTS", sheet_no=f"A-12/{number}",
                sheet_tag="A3L", short_ref=short_audit_ref(audit_tag), status_text="PRELIMINARY 3D",
                plan_width_ratio=.76,
            )

        section_views = draw_section_cut_sheets(
            c, scene, model_section_cuts(ancillary, scene), ancillary.get("roof_planes") or [],
            first_number=6, open_sheet=open_sheet,
        )
        section_sheets = list(dict.fromkeys(row["sheet"] for row in section_views))
        page_count += len(section_sheets)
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
                "sheet_count": page_count,
                "sheet_ids": ["A-12/1", *(["A-12/2"] if stairs else []), "A-12/3", "A-12/4", "A-12/5",
                              *section_sheets],
                "section_views": section_views,
                "coordination_views": list(COORDINATION_VIEWS),
                "coordination_counts": counts,
                "preview_binding": {
                    "project": str(input_data.project_id), "spec": resolved_spec_id,
                    "run": str(input_data.design_run_id), "sha256": sha256(content).hexdigest(),
                    "cut_storeys": [str(st.get("id") or "") for st in cut_storeys],
                },
                "has_stair_diagram": bool(stairs),
                "source_status": "preliminary",
                "source_data_contract": {
                    "document_code": self.document_code(),
                    "source_status": "preliminary",
                    "data_present": True,
                    "required_sources": {"storeys": len(storeys), "stairs": len(stairs)},
                },
            },
        )
