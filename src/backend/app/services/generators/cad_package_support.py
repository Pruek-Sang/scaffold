"""Source-linked support files for an engineer-takeover CAD package.

The helpers in this module only serialize an existing CAD package contract.
They do not read the Brief, query the database, or derive engineering values.
"""

from __future__ import annotations

from app.services.generators.pdf_archival import finalize_archival_pdf

import hashlib
import io
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.generators.cad_package_contract import CadPackageContract, paper_source_status_label
from app.services.generators.pdf_fonts import get_pdf_font_name


CAD_CROSS_ARTIFACT_TRACE_SCHEMA = "scaffold.cad_cross_artifact_trace/1"
CAD_SUPPORT_ASSET_SCHEMA = "scaffold.cad_support_assets/1"
_ASSET_DIR = Path(__file__).resolve().parents[2] / "assets" / "cad"
_SUPPORT_ASSETS = {
    "SCAFFOLD.dws": "SCAFFOLD.dws",
    "plot-styles/SCAFFOLD-MONO.ctb": "SCAFFOLD-MONO.ctb",
}

CAD_README_MEMBER = "README-CAD.txt"
CAD_README = (
    "PRELIMINARY / NOT FOR CONSTRUCTION\n\n"
    "ไฟล์ในชุดนี้\n"
    "{drawings_th}"
    "- ถ้าไม่มี .dwg ของแบบที่ต้องการ ให้เปิดไฟล์ DXF ในโปรแกรม CAD แล้วใช้ Save As เลือกชนิด DWG\n"
    "- SCAFFOLD.dws เป็นไฟล์มาตรฐานเลเยอร์และตัวอักษร ไม่ใช่แบบบ้าน\n"
    "- บ้านที่ออกแบบระบบเหล่านี้ไว้จะมีไฟล์เพิ่ม: P-SITE.dxf ท่อนอกบ้านและบ่อ, E-NETWORK-F1.dxf จุดและสายสื่อสารแยกชั้น,\n"
    "  M-COOLING.dxf แอร์และท่อน้ำยา เส้นในไฟล์เหล่านี้มีระดับจริงในแกน Z จึงวัดความยาวได้ตรงกับ BOQ\n\n"
    "ก่อนเปิดแบบ\n"
    "1. แตกไฟล์ ZIP ทั้งชุดก่อน อย่าเปิดแบบจากใน ZIP\n"
    "2. แบบใช้ฟอนต์ Sarabun ซึ่งอยู่ในโฟลเดอร์ fonts ถ้าโปรแกรม CAD ตั้งรายการค้นหาฟอนต์ได้ ให้เพิ่มโฟลเดอร์นี้\n"
    "   บางโปรแกรม เช่น CADCraft ไม่อ่านฟอนต์ที่วางข้างไฟล์และใช้ฟอนต์ของตัวเองแทน\n"
    "   ป้ายข้างผังและชื่อห้องล็อกความกว้างหรือบรรทัดไว้แล้ว จึงไม่ชนกัน แต่หน้าตาตัวอักษรจะต่างจาก PDF\n"
    "3. พิมพ์ด้วย plot-styles/SCAFFOLD-MONO.ctb\n\n"
    "เมื่อแก้แบบใน CAD\n"
    "- เลขประตู หน้าต่าง และเสา เป็นส่วนหนึ่งของ Block จึงเลื่อนและหมุนตามกัน\n"
    "- ป้ายที่มีเส้นนำ สายไฟ ท่อ ระยะ และช่องเปิดในผนัง ไม่เลื่อนตาม Block ต้องแก้เอง\n"
    "- รหัสของแต่ละชิ้นอยู่ใน Properties ของ Block ช่อง TAG\n"
    "- การแก้ในไฟล์ CAD ไม่ย้อนกลับไปที่โมเดล IFC หรือ BOQ ถ้าต้องการให้ทุกเอกสารตรงกัน ให้แก้ในเว็บแล้วสร้างเอกสารใหม่\n\n"
    "{drawings_en} If a .dwg is missing, open the DXF in a\n"
    "CAD program and use Save As. SCAFFOLD.dws is the layer and text standards file, not a drawing of the house.\n"
    "P-SITE, E-NETWORK and M-COOLING hold the site pipes, the network and the air conditioning when the house has\n"
    "them. Their lines carry real levels, so a measured length is the length in the BOQ.\n\n"
    "Extract the whole ZIP first. The drawings use the Sarabun font in the fonts folder; add that folder to the\n"
    "font search path if the CAD program has one. Some programs, CADCraft for example, ignore a font beside the\n"
    "file and use their own; plan callouts and room names keep their width or line breaks. Door, window and column marks move with their blocks. Leader labels,\n"
    "wires, pipes, dimensions and wall openings do not. CAD edits do not return to the model, the IFC or the BOQ.\n"
)


def cad_readme(*, has_dwg: bool) -> bytes:
    """Describe only the files actually delivered, including partial conversions."""
    thai = "- ไฟล์แบบคือไฟล์นามสกุล .dxf ชุดนี้ไม่มีไฟล์ .dwg\n"
    english = "The drawings are the .dxf files. This package has no .dwg file."
    if has_dwg:
        thai = ("- ไฟล์แบบต้นฉบับคือไฟล์นามสกุล .dxf\n"
                "- ไฟล์ .dwg ในโฟลเดอร์ native แปลงจาก DXF ชื่อเดียวกัน ดูผลรายไฟล์ใน trace.json\n")
        english = ("The source drawings are the .dxf files. The native folder contains converted .dwg copies. "
                   "See trace.json for the result of each conversion.")
    return CAD_README.format(drawings_th=thai, drawings_en=english).encode("utf-8-sig")


def load_cad_support_assets() -> tuple[dict[str, bytes], dict[str, Any]]:
    """Load versioned native CAD assets and return byte-level provenance."""

    content: dict[str, bytes] = {}
    rows: list[dict[str, Any]] = []
    for package_path, asset_name in _SUPPORT_ASSETS.items():
        asset_path = _ASSET_DIR / asset_name
        try:
            data = asset_path.read_bytes()
        except OSError as exc:
            raise ValueError(f"Required CAD support asset is unavailable: {asset_path}") from exc
        if package_path.endswith(".dws") and not data.startswith(b"AC10"):
            raise ValueError(f"CAD standards asset is not a native DWS/DWG file: {asset_path}")
        if package_path.endswith(".ctb") and not data.startswith(
            b"PIAFILEVERSION_2.0,CTBVER1"
        ):
            raise ValueError(f"CAD plot-style asset is not a native CTB file: {asset_path}")
        content[package_path] = data
        rows.append(
            {
                "package_path": package_path,
                "asset_name": asset_name,
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
                "native_format": "DWS" if package_path.endswith(".dws") else "CTB",
                "provenance": (
                    "AutoCAD 2026 SAVEAS Standards from the canonical SCAFFOLD "
                    "layer/text/dimension-style registry."
                    if package_path.endswith(".dws")
                    else "AutoCAD 2026 monochrome CTB with charcoal ink #1E242C; "
                    "the 255 ACI entries preserve entity lineweights."
                ),
            }
        )
    return content, {"schema": CAD_SUPPORT_ASSET_SCHEMA, "files": rows}


def _sheet_ids(
    contract: CadPackageContract,
    *,
    discipline: str,
    model_kinds: Sequence[str],
    floor_number: int | None = None,
) -> list[str]:
    discipline_file = next(
        (item for item in contract.files if item.discipline == discipline),
        None,
    )
    if discipline_file is None:
        return []
    return [
        sheet.sheet_id
        for sheet in discipline_file.sheets
        if sheet.model_kind in model_kinds
        and (floor_number is None or sheet.floor_number == floor_number)
    ]


def _cad_targets(
    contract: CadPackageContract,
    *,
    discipline: str,
    model_kinds: Sequence[str],
    floor_number: int | None = None,
) -> list[dict[str, str]]:
    discipline_file = next(
        (item for item in contract.files if item.discipline == discipline),
        None,
    )
    if discipline_file is None:
        return []
    return [
        {"file_name": discipline_file.file_name, "sheet_id": sheet_id}
        for sheet_id in _sheet_ids(
            contract,
            discipline=discipline,
            model_kinds=model_kinds,
            floor_number=floor_number,
        )
    ]


def build_cad_cross_artifact_trace(
    contract: CadPackageContract,
    drawing_set_payload: Mapping[str, Any],
) -> dict[str, Any]:
    """Map source IDs to CAD files/sheets without claiming missing export parity."""

    composition = drawing_set_payload.get("composition")
    if not isinstance(composition, Mapping):
        raise ValueError("DrawingSet composition is required for CAD cross-artifact trace")
    entries: list[dict[str, Any]] = []
    floors = composition.get("floors")
    for floor in floors if isinstance(floors, list) else []:
        if not isinstance(floor, Mapping):
            continue
        floor_number = int(floor.get("floor_number") or 0)
        architecture_targets = _cad_targets(
            contract,
            discipline="architecture",
            model_kinds=("floor_plan",),
            floor_number=floor_number,
        )
        for collection_name, id_key, semantic_type in (
            ("rooms", "id", "room"),
            ("openings", "id", "opening"),
        ):
            rows = floor.get(collection_name)
            for row in rows if isinstance(rows, list) else []:
                if not isinstance(row, Mapping) or not row.get(id_key):
                    continue
                entries.append(
                    {
                        "semantic_type": semantic_type,
                        "semantic_id": str(row[id_key]),
                        "floor_number": floor_number,
                        "source_ref": row.get("source_ref") or {},
                        "cad_targets": architecture_targets,
                        "external_artifact_status": "NEEDS_EXPORT_REGISTRY_EVIDENCE",
                    }
                )

    for row in composition.get("devices", []):
        if not isinstance(row, Mapping) or not row.get("circuit_id"):
            continue
        floor_number = int(row.get("floor_number") or 0)
        entries.append(
            {
                "semantic_type": "circuit",
                "semantic_id": str(row["circuit_id"]),
                "floor_number": floor_number,
                "source_ref": row.get("source_ref") or {},
                "cad_targets": _cad_targets(
                    contract,
                    discipline="electrical",
                    model_kinds=("lighting_rcp", "power_plan", "sld", "panel_schedule"),
                    floor_number=None,
                ),
                "external_artifact_status": "NEEDS_EXPORT_REGISTRY_EVIDENCE",
            }
        )

    for row in composition.get("fixtures", []):
        if not isinstance(row, Mapping):
            continue
        fixture_id = row.get("fixture_id") or row.get("plumbing_fixture_id") or row.get("id")
        if not fixture_id:
            continue
        floor_number = int(row.get("floor_number") or 0)
        entries.append(
            {
                "semantic_type": "fixture",
                "semantic_id": str(fixture_id),
                "floor_number": floor_number,
                "source_ref": row.get("source_ref") or {},
                "cad_targets": _cad_targets(
                    contract,
                    discipline="sanitary",
                    model_kinds=(
                        "sanitary_plan",
                        "sanitary_plan_zone",
                        "sanitary_riser",
                        "fixture_pipe_schedule",
                    ),
                    floor_number=None,
                ),
                "external_artifact_status": "NEEDS_EXPORT_REGISTRY_EVIDENCE",
            }
        )

    for row in composition.get("routes", []):
        if not isinstance(row, Mapping):
            continue
        route_id = row.get("source_route_id") or row.get("route_id")
        if not route_id:
            continue
        floor_number = int(row.get("floor_number") or 0)
        entries.append(
            {
                "semantic_type": "route",
                "semantic_id": str(route_id),
                "floor_number": floor_number,
                "source_ref": row.get("source_ref") or {},
                "cad_targets": _cad_targets(
                    contract,
                    discipline="sanitary",
                    model_kinds=(
                        "sanitary_plan",
                        "sanitary_plan_zone",
                        "sanitary_riser",
                    ),
                    floor_number=None,
                ),
                "external_artifact_status": "NEEDS_EXPORT_REGISTRY_EVIDENCE",
            }
        )

    payload: dict[str, Any] = {
        "schema": CAD_CROSS_ARTIFACT_TRACE_SCHEMA,
        "lineage": dict(contract.lineage),
        "drawing_model_hash": contract.drawing_model_hash,
        "status": "NEEDS_EXPORT_REGISTRY_EVIDENCE",
        "entries": sorted(
            entries,
            key=lambda item: (item["semantic_type"], item["semantic_id"]),
        ),
        "unproven_domains": [
            "Canvas/PDF/XLSX bytes from the same export registry",
            "BOQ row parity",
            "dimension-label parity against paired floor-plan PDF",
        ],
    }
    semantic_payload = dict(payload)
    payload["trace_hash"] = hashlib.sha256(
        json.dumps(
            semantic_payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()
    return payload


_GAP_TITLES = {
    "ARCH_ROAD_WIDTH_SOURCE_GAP": "ความกว้างถนนหน้าแปลง",
    "FASCIA_CATALOG_PRICE_AND_BOQ_ROUTING_NEEDS_REVIEW": "ราคาและปริมาณเชิงชาย",
    "FASCIA_MATERIAL_FIXING_NEEDS_ENGINEER_INPUT": "วัสดุและการยึดเชิงชาย",
    "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT": "การระบายน้ำหลังคา",
    "ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT": "ขอบเขตรูปหลังคา",
    "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT": "โครงหลังคา",
    "SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT": "ชุดประกอบฝ้าชายคา",
    "ARCH_STAIR_DETAIL_SOURCE_GAP": "รายละเอียดบันได",
    "CEILING_FINISH_SOURCE_GAP": "ผิวสำเร็จฝ้าเพดาน",
    "ELECTRICAL_SERVICE_MAIN_BREAKER_TYPE_GAP": "ชนิดเมนเบรกเกอร์",
    "ELECTRICAL_SERVICE_MAIN_BREAKER_POLES_GAP": "จำนวนขั้วเมนเบรกเกอร์",
    "ELECTRICAL_PANEL_BUS_RATING_A_GAP": "พิกัดกระแสบัสบาร์",
    "ELECTRICAL_PANEL_USABLE_WAYS_GAP": "จำนวนช่องใช้งานในตู้ไฟ",
    "ELECTRICAL_PANEL_MODULE_CAPACITY_GAP": "ความจุโมดูลในตู้ไฟ",
    "ELECTRICAL_PANEL_WAY_LAYOUT_GAP": "ผังอุปกรณ์ภายในตู้ไฟ",
    "SANITARY_ROUTE_TAKEOFF_SOURCE_GAP": "ปริมาณท่อจากแนวเดินจริง",
    "SANITARY_FIXTURE_HOST_SOURCE_GAP": "จุดติดตั้งสุขภัณฑ์",
    "SANITARY_FIXTURE_OUTLET_SOURCE_GAP": "ตำแหน่งทางออกของสุขภัณฑ์",
    "SANITARY_FIXTURE_INSTALLATION_CLEARANCE_GAP": "ระยะเผื่อติดตั้งสุขภัณฑ์",
    "STRUCTURAL_PRELIMINARY_ONLY": "โครงสร้างเบื้องต้น",
    "stair_coordination_source_gap": "การประสานบันไดกับโครงสร้าง",
    "STOREY_JUNCTION_UNRESOLVED": "รอยต่อระหว่างชั้น",
    "ARCH_SECTION_OPENING_ASSEMBLY_SOURCE_GAP": "ชุดประกอบช่องเปิดในรูปตัด",
    "column_intersection_needs_source_geometry": "ตำแหน่งเสาตัดกับองค์ประกอบอื่น",
}


def build_assumptions_and_gaps_pdf(
    contract: CadPackageContract,
    engineering_gaps: Mapping[str, Any],
) -> bytes:
    """Render a human-readable, non-construction gap register from the contract."""

    buffer = io.BytesIO()
    page_width, page_height = A4
    canvas = pdf_canvas.Canvas(buffer, pagesize=A4, pageCompression=1)
    canvas.setTitle("SCAFFOLD CAD Assumptions and Engineering Gaps")
    left = 42.0
    top = page_height - 42.0
    y = top

    def begin_page() -> None:
        nonlocal y
        y = top
        canvas.setFont(get_pdf_font_name(bold=True), 13)
        canvas.drawString(left, y, "รายการตรวจแบบและข้อมูลที่ยังขาด")
        canvas.drawRightString(page_width - left, y, f"หน้า {canvas.getPageNumber()}")
        y -= 19
        canvas.setFont(get_pdf_font_name(bold=True), 10)
        canvas.drawString(left, y, "NOT FOR CONSTRUCTION - ENGINEER REVIEW REQUIRED")
        y -= 19

    def draw_line(value: str, *, bold: bool = False, size: float = 10.0) -> None:
        nonlocal y
        font = get_pdf_font_name(bold=bold)
        for line in simpleSplit(value, font, size, page_width - 2 * left) or [""]:
            if y < 48.0:
                canvas.showPage()
                begin_page()
            canvas.setFont(font, size)
            canvas.drawString(left, y, line)
            y -= size + 5.0

    begin_page()
    draw_line("แบบเบื้องต้น ห้ามใช้ก่อสร้างจนกว่าวิศวกรจะตรวจและรับรอง", bold=True)
    draw_line("สถานะข้อมูล · " + paper_source_status_label(contract.source_status))
    coordinate = contract.coordinate_system
    draw_line(
        f"WCS · X = {coordinate.x_axis}, Y = {coordinate.y_axis}, {coordinate.units}, "
        f"{coordinate.orientation}, {coordinate.building_rotation_deg:g} deg"
    )
    draw_line("ที่มาของพิกัด · " + paper_source_status_label(coordinate.source_status))
    y -= 5
    draw_line("สถานะแต่ละชุดแบบ", bold=True, size=11)
    for discipline in contract.files:
        status = discipline.final_status.replace("_", " ").lower()
        draw_line(f"{discipline.file_name} · {len(discipline.sheets)} แผ่น · "
                  f"รอตรวจ {len(discipline.gaps)} รายการ · {status}")
    for omission in contract.not_generated:
        draw_line(f"{omission.discipline.replace('_', ' ')} · {omission.status.replace('_', ' ')} · "
                  f"{omission.reason}")
    draw_line("งานที่ยังไม่ได้จัดทำ", bold=True, size=11)
    for capability in contract.unsupported_capabilities:
        draw_line(str(capability).replace("_", " "))
    y -= 5
    draw_line("รายการที่ต้องตรวจเพิ่มเติม", bold=True, size=11)
    gap_rows = engineering_gaps.get("gaps")
    references: list[tuple[int, str]] = []
    roof_sources: set[tuple[str, str]] = set()
    if isinstance(gap_rows, list) and gap_rows:
        for index, gap in enumerate(gap_rows, 1):
            if not isinstance(gap, Mapping):
                raise ValueError("Invalid engineering gap record")
            code = str(gap.get("code") or "UNSPECIFIED")
            references.append((index, code))
            title = _GAP_TITLES.get(code.split(":")[0], "ตรวจข้อมูลประกอบแบบ")
            status = str(gap.get("severity") or "needs_review").replace("_", " ")
            if gap.get("blocks_final") or status == "blocking":
                status = "ยังออกแบบฉบับสมบูรณ์ไม่ได้"
            if y < 82:
                canvas.showPage()
                begin_page()
            planes = [str(plane.get("label") or plane.get("roof_plane_id"))
                      for plane in gap.get("roof_planes") or () if plane.get("label") or plane.get("roof_plane_id")]
            roof_sources.update((str(plane["label"]), str(plane["roof_plane_id"]))
                                for plane in gap.get("roof_planes") or ()
                                if plane.get("label") and plane.get("roof_plane_id"))
            affected = " · ผืนหลังคา " + ", ".join(planes) if planes else ""
            draw_line(f"{index}. {title}{affected} · {gap.get('file_name') or 'ทั้งชุด'} · {status}", bold=True)
            message = str(gap.get("message") or "รอรายละเอียดจากวิศวกร")
            for field, label in (
                ("main_breaker_type", "main breaker type"),
                ("main_breaker_poles", "number of main breaker poles"),
                ("bus_rating_a", "busbar rating (A)"),
                ("usable_ways", "usable circuit positions"),
                ("module_capacity", "module capacity"),
            ):
                message = message.replace(field, label)
            draw_line(message.replace("_", " "))
    else:
        draw_line("ไม่มีรายการที่ระบุไว้ ยังต้องผ่านการตรวจของวิศวกร")
    review = engineering_gaps.get("evidence_review")
    closed = review.get("resolved") if isinstance(review, Mapping) else None
    if closed:
        y -= 5
        draw_line("รายการที่มีหลักฐานเบื้องต้นแล้ว ไม่ใช่การรับรองแบบหรือราคา", bold=True, size=11)
        for row in closed:
            draw_line(f"{_GAP_TITLES.get(row['code'], 'ตรวจข้อมูลประกอบแบบ')} · {row['file_name']}", bold=True)
            draw_line(row["basis"])
            for item in row["assumptions"]:
                draw_line(f"{item['status']} · {item['name'].replace('_', ' ')} = {item['value']:g} {item['unit']} · "
                          f"{item['source']}")
            draw_line("ยังเหลือ · " + row["remaining"])
    products = review.get("products") if isinstance(review, Mapping) else None
    if products:
        y -= 5
        draw_line("สินค้าอ้างอิงสำหรับแบบร่าง ยังไม่ใช่สินค้าที่เลือก และไม่ปิดรายการข้างต้น", bold=True, size=11)
        for row in products:
            draw_line(f"{row['name']} · {row['code']}", bold=True)
            for model in row["models"]:
                length = f" ยาว {model['length_m']:g} ม." if "length_m" in model else ""
                draw_line(f"รหัส {model['sku']}{length} · {model['price_thb']:,.2f} บาทต่อ{model['unit']} "
                          f"เฉพาะวัสดุ · {model['price_source']} · อ่านเมื่อ {model['checked']}")
            for line in row["installation"]:
                draw_line(line)
            draw_line("ที่มา · " + row["guide"])
            draw_line("ยังเหลือ · " + row["remaining"])
    rain = review.get("rain") if isinstance(review, Mapping) else None
    if rain:
        y -= 5
        draw_line(f"ตรวจรางและท่อน้ำฝนกับฝน{rain[0]['place']} เป็นพื้นที่อ้างอิง ยังไม่ใช่ที่ดินที่สำรวจ", bold=True, size=11)
        for number, row in enumerate(rain, 1):
            draw_line(f"หลังคา {row.get('roof') or number} · แบบร่างใช้ {row['design_mm_h']:g} มม./ชม. · "
                      f"จุดที่รับน้อยที่สุด {row['weakest']} รับได้ถึง {row['limit_mm_h']:.0f} มม./ชม.", bold=True)
            for storm in row["storms"]:
                draw_line(f"ฝน {row['minutes']:g} นาที คาบ {storm['years']} ปี {storm['mm_h']:.0f} มม./ชม. · "
                          + ("รับได้" if storm["passes"] else "ไม่พอ"))
            draw_line(f"ฝนสูงสุดที่บันทึก {row['record_years']} {row['record_mm_h']:.0f} มม./ชม. · "
                      + ("รับได้" if row["record_passes"] else "ไม่พอ"))
            draw_line(f"ฝน 5 นาที คาบ {row['storms'][-1]['years']} ปี {row['short_mm_h']:.0f} มม./ชม. "
                      "คำนวณนอกช่วงข้อมูลของสูตร · " + ("รับได้" if row["short_passes"] else "ไม่พอ"))
            for item in row["receivers"]:
                draw_line(f"{item['receiver_ref']} ต้องรับ {item['flow_lpm']:.0f} ลิตร/นาที ที่ "
                          f"{row['receiver_mm_h']:.0f} มม./ชม."
                          + ("" if item["rated"] else " · ยังไม่มีค่ากำลังรับ"))
        draw_line("ที่มา · " + rain[0]["source"])
        draw_line("ยังเหลือ · " + rain[0]["remaining"])

    # Keep the exact, searchable evidence required by the existing CAD truth gate.
    canvas.showPage()
    begin_page()
    draw_line("Technical reference · ภาคผนวกสำหรับตรวจย้อนกลับ", bold=True, size=12)
    for key, title in (("project_id", "โครงการ"), ("spec_id", "ข้อกำหนด"),
                       ("design_run_id", "รอบออกแบบ"), ("export_id", "ชุดส่งออก")):
        draw_line(f"{title} · {contract.lineage[key]}")
    draw_line(f"ลายนิ้วมือแบบ SHA-256 · {contract.drawing_model_hash}", size=9)
    for label, plane_id in sorted(roof_sources):
        draw_line(f"ผืนหลังคา {label} · {plane_id}", size=9)
    if references:
        draw_line("เลขรายการในรายงานและรหัสสำหรับเทียบทะเบียน", bold=True)
    for index, code in references:
        draw_line(f"{index}. {code}", size=9)
    canvas.save()
    return finalize_archival_pdf(buffer.getvalue())
