"""Supplement BOQ-SAN with a per-leg P02 and an unpriced S09 register for coordination."""
from __future__ import annotations

from typing import Any

from app.services.calculators.pipe_dimensions import PROFILE
from app.services.generators.base import GeneratorInput
from app.services.generators.floor_plan_pdf_generator import compile_plan_scene
from app.services.generators.pipe_line_sheet import route_marks
from app.services.generators.sanitary_route_model import SanitaryRouteModel
from app.services.generators.site_setting_out_sheet import read_site_setting_out
from app.services.pipe_coordination import alternatives, opening_rows, pipe_rows
from app.services.sanitary_site_works import drafted_site_works

Row = dict[str, Any]


def _page(book: Any, name: str, note: str, labels: tuple[str, ...]) -> Any:
    from openpyxl.styles import Alignment

    sheet = book.create_sheet(name)
    sheet.append([name + " · PRELIMINARY / NOT FOR CONSTRUCTION"])
    sheet.append([note])
    for i in (1, 2):
        sheet.merge_cells(start_row=i, end_row=i, start_column=1, end_column=len(labels))
        sheet.cell(i, 1).alignment = Alignment(wrap_text=True, vertical="center")
        sheet.row_dimensions[i].height = 36 if i == 1 else 65
    sheet.append(labels)
    sheet.row_dimensions[3].height = 44
    sheet.freeze_panes = "C4"
    return sheet


def _line(page: Any, *cells: Any) -> None:
    page.append(cells)
    index = page.max_row
    for cell in page[index]:
        if isinstance(cell.value, str):
            cell.data_type = "s"  # Includes untrusted remarks from professional inputs.
        elif isinstance(cell.value, (int, float)):
            cell.number_format = "0.0000" if isinstance(cell.value, float) else "0"
    page.row_dimensions[index].height = 65


def _pair(pair: tuple[Any, Any]) -> str:
    return " → ".join("–" if n is None else f"{n:+.4f}" for n in pair)


def write_review(book: Any, legs: list[Row], slots: list[Row]) -> None:
    page = _page(book, "P02 ระดับท่อ",
                 "อ้างแกนแบบ (ม.) แยกช่วงตามทิศบันทึก ลาดบวกเมื่อปลายต่ำลง แนวดิ่งไม่มีความลาดหรือท้องท่อแนวราบ "
                 "OD จากชุดขนาดของ Run ตาม STD-PIPE-01/02 · PVC DN50 ตรงขนาดซื้อ 55 · ท้องในใช้ความหนาจาก P02 เท่านั้น "
                 "ช่องว่างรอข้อมูล ห้ามใช้สั่งซื้อ",
                 ("รายการ", "ช่วง", "ระบบ", "วัสดุ / ชั้นที่ระบุ", "DN", "OD มม.", "หนา มม.", "แกนต้น → ปลาย ม.",
                  "ใต้ท่อนอก ม.", "ท้องท่อใน ม.", "ลาดจริง %", "ลาดแบบ %", "จุดยึด / จำกัด มม.", "ตรวจเพิ่ม"))
    site = _page(book, "P02 แนวฝัง",
                 "ดินร่างวัดถึงผิวบนท่อตรงช่วงตื้นสุดของแต่ละช่วง ค่าใต้ทางรถวัดเฉพาะส่วนตัดแนว X3 ตามผิวลาดร่าง "
                 "ไม่รวมข้อต่อ · STD-PIPE-03 รอยืนยันดินจริง ระดับจุดรับ ปลอก แรงรถและแบบป้องกัน ช่องว่างรอข้อมูล",
                 ("รายการ", "ช่วง", "ต้น XYZ ม.", "ปลาย XYZ ม.", "OD มม.", "ดินคลุม ม.", "แนว X3",
                  "คลุมใต้ทางรถ ม.", "คลุมที่ระบุ มม.", "ปลอก / ป้องกันที่ระบุ"))
    for r in legs:
        support = f"{r['supports']} / {r['spacing']:g}" if r["supports"] else "–"
        _line(page, r["mark"], r["leg"], r["system"], r["product"] or r["material"] or "รอวัสดุ", r["dn"],
              r["od"], r["wall"], _pair((r["start"][2], r["end"][2])), _pair(r["under"]), _pair(r["invert"]),
              r["slope"], r["target"], support, r["note"])
        if r["road"] != "–":
            _line(site, r["mark"], r["leg"], ", ".join(f"{v:.4f}" for v in r["start"]),
                  ", ".join(f"{v:.4f}" for v in r["end"]), r["od"], r["soil"], r["road"], r["cover"],
                  r["requested"].get("cover_mm"), r["requested"].get("sleeve"))
    choices = _page(book, "P02 เทียบขนาด",
                    "ASSUMED · เปรียบเทียบช่วงไม่ดิ่งที่ต่ำสุดต่อแนว ยังไม่ได้เลือกชั้นท่อ ไม่ปรับราคา "
                    "PVC เทียบมิติท่อแรงดันตาม มอก. 17-2561 ตาราง 2 ไม่รับรองการใช้งานระบายน้ำ "
                    "PPR ตาม STD-PIPE-02 รอยืนยันรุ่น · การเปลี่ยนชั้นโดย OD คงเดิมไม่เพิ่มดินคลุม",
                    ("รายการ", "ช่วง", "วัสดุ", "DN", "OD มม.", "ชั้นสมมติ", "หนา มม.", "รูใน มม.",
                     "ใต้ท่อนอก ม.", "ท้องในสมมติ ม."))
    for r in alternatives(legs):
        _line(choices, r["mark"], r["leg"], r["material"], r["dn"], r["od"], r["series"], r["wall"],
              r["bore"], r["under"], r["invert"])
    openings = _page(book, "S09 จุดตรวจช่อง",
                     "จุดบนแกนที่ต้องตรวจ ไม่ใช่พิกัดอนุมัติเจาะ · XYZ อ้างแบบ Z เทียบ FFL ชั้นใกล้สุด "
                     "ระยะหลวมต่อข้างสมมติช่องกลมร่วมศูนย์ ไม่รวมข้อต่อ ฉนวนและสมอ · ER-1 รอขนาดนอกจริง "
                     "ต้องตรวจโครงสร้างและการอุดช่องทุกจุด ไม่รวมราคา",
                     ("รายการ S09", "แนว", "ประเภท", "ชิ้นส่วน", "ชั้น", "X ม.", "Y ม.", "Z ม.", "จาก FFL ม.",
                      "OD มม.", "ช่อง มม.", "หลวม มม.", "ข้อมูลที่ระบุ", "สถานะ"))
    for r in slots:
        detail = " / ".join(x for x in (r["detail"], r["given"].get("fire_seal"), r["given"].get("trim_bars")) if x)
        _line(openings, r["code"], r["mark"], r["kind"], r["host"], r["floor"], *r["xyz"], r["offset"],
              r["od"], r["opening"], r["gap"], detail, r["note"])
    for sheet in (page, site, choices, openings):
        sheet.auto_filter.ref = f"A3:{sheet.cell(3, sheet.max_column).column_letter}{sheet.max_row}"


def coordination_sheets(book: Any, source: GeneratorInput, register: Row, model: SanitaryRouteModel,
                        axes: Row, hits: list[Row]) -> None:
    spec = source.spec_json
    if spec.get("pipe_dimension_profile") != PROFILE:
        return
    scene = compile_plan_scene(source)
    if scene is None:
        return
    site = read_site_setting_out(source, scene) if getattr(source, "dxf_composition", None) else None
    marks = route_marks(model)
    pipes: list[Row] = [{"id": s.segment_id, "mark": marks[s.segment_id], "site": False, "points": axes[s.segment_id],
              "system": s.system_class, "diameter_mm": s.diameter_mm, "slope": s.slope_label, "material": s.material}
             for s in model.segments]
    works = drafted_site_works(register) or {}
    pipes += [{**p, "mark": p["id"], "site": True, "points": [tuple(pt) for pt in p["points"]]}
              for p in works.get("pipes", [])]
    electrical = (source.calc_results or {}).get("electrical") or {}
    write_review(book, pipe_rows(pipes, spec, register, site), opening_rows(pipes, spec, electrical, scene, hits))
