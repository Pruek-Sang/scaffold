"""Supplement BOQ-SAN with a per-leg P02 and an unpriced S09 register for coordination."""
from __future__ import annotations

from typing import Any

from app.services.calculators.pipe_dimensions import PROFILE
from app.services.generators.base import GeneratorInput
from app.services.generators.floor_plan_pdf_generator import compile_plan_scene
from app.services.generators.pipe_line_sheet import route_marks
from app.services.generators.sanitary_route_model import SanitaryRouteModel
from app.services.generators.site_setting_out_sheet import read_site_setting_out
from app.services.calculators.pipe_design import DEFLECTION_PERCENT, SHALLOW_M, SOURCES
from app.services.calculators.slab_openings import BASIS
from app.services.pipe_coordination import alternatives, opening_rows, pipe_rows
from app.services.pipe_engineering import pipe_design_rows, slab_opening_rows, wall_sleeve_rows, with_ground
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


def write_design(book: Any, pipes: list[Row], openings: list[Row], sleeves: list[Row]) -> None:
    """Calculated proposals. Quantities are printed here without a price."""
    slabs = [r["slab"] for r in pipes if r["slab"]]
    page = _page(book, "P02 คำนวณ",
                 f"{SOURCES['pipe']} · {SOURCES['ring']} · {SOURCES['wheel']} · {SOURCES['flow']} · {SOURCES['assumed']} · "
                 f"ใต้ล้อต้องลึกอย่างน้อย {SHALLOW_M:g} ม. หรือมีแผ่นคร่อม · แผ่นคร่อม {len(slabs)} จุด "
                 f"{sum(s['concrete_m3'] for s in slabs):.3f} ม.3 ไม่รวมราคา · ENGINEER_VERIFY",
                 ("รายการ", "ช่วง", "DN", "ชั้นที่เสนอ", "OD มม.", "หนา มม.", "ยาว ม.", "ใต้ท่อนอก ม.", "ท้องท่อใน ม.",
                  "ดินคลุมคิด ม.", "น้ำหนักบน", "ดิน + จร kPa", f"ยุบ % (≤{DEFLECTION_PERCENT:g})", "เทียบชั้น %",
                  "ไหล / ความจุครึ่งท่อ ล./วิ", "ความเร็ว ม./วิ", "ป้องกัน", "สถานะ", "หมายเหตุ"))
    for r in pipes:
        check, flow, slab = r["check"], r.get("flow"), r["slab"]
        _line(page, r["mark"], r["leg"], r["dn"], f"PVC {r['class']}" + (" ASSUMED" if r["proposed"] else ""), r["od_mm"],
              r["wall_mm"], r["length_m"], r["outside_m"], r["invert_m"], r["cover_m"],
              ("ล้อรถ" if r["wheel"] else "คนเดิน") if check and r["cover_m"] is not None else "–",
              f"{check['soil_kpa']:g} + {check['live_kpa']:g}" if check and r["cover_m"] is not None else "–",
              check["deflection_percent"] if check and r["cover_m"] is not None else None,
              " · ".join(f"{k}: {v:g}" for k, v in r["others"].items()) if r["cover_m"] is not None else "–",
              f"{flow['flow_l_s']:g} / {flow['capacity_l_s']:g}" if flow else "–", flow["velocity_m_s"] if flow else None,
              f"คสล. {slab['width_m']:g}x{slab['depth_m']:g}x{slab['length_m']:g} ม. {slab['bars']}" if slab else "–",
              r["status"], r["note"])
    steel = sum(r.get("trim_kg") or 0 for r in openings)
    page = _page(book, "S09 ออกแบบพื้น",
                 f"{BASIS} · เหล็กเสริมรอบช่องรวม {steel:.3f} กก. ไม่รวมราคา · เสนอเพื่อให้วิศวกรตรวจ ห้ามเจาะคานและเสา",
                 ("รายการ S09", "แนว", "ชั้น", "ห้อง", "แนวเสา มม.", "X ม.", "Y ม.", "Z ม.", "ช่อง / ปลอก", "ห่างข้าง มม.",
                  "กลุ่ม", "ห่างคานหรือเสา มม.", "ใกล้", "เหล็กพื้น", "เหล็กเสริมรอบช่อง", "เฉือน", "อุดช่อง", "สถานะ", "หมายเหตุ"))
    for r in openings:
        group = f"{r['group']} {r['group_mm'][0]}x{r['group_mm'][1]}" if r.get("group") else "–"
        _line(page, r["code"], r["mark"], r["floor"], r["room"] or "–", r["grid"], r["x_m"], r["y_m"], r["z_m"],
              r.get("opening") or "–", r.get("gap_mm"), group, r.get("edge_mm"), r.get("near"), r.get("bars") or "–",
              r.get("trim_text") or "–", r.get("shear_ratio"), r["seal"], r["status"],
              " / ".join(n for n in ("ห้ามเจาะก่อนวิศวกรอนุมัติ", r["note"]) if n))
    page = _page(book, "S09 ปลอกผนัง",
                 "ผนังก่อไม่รับโครงสร้าง ปลอกเผื่อรอบท่ออย่างน้อย 9 มม. · ท่อที่วิ่งในผนังฝังได้ไม่เกิน 1/3 ของความหนา ASSUMED · "
                 "ผนังที่วิศวกรกำหนดให้กันไฟต้องใช้วัสดุอุดกันไฟ · ไม่รวมราคา",
                 ("รายการ S09", "แนว", "ชั้น", "แนวเสา มม.", "X ม.", "Y ม.", "Z ม.", "OD มม.", "ผนัง มม.", "ลักษณะ",
                  "ช่อง / ปลอก", "อุดช่อง", "สถานะ", "หมายเหตุ"))
    for r in sleeves:
        _line(page, r["code"], r["mark"], r["floor"], r["grid"], *r["xyz"], r["od_mm"], r["wall_mm"],
              "ตัดผนัง" if r["kind"] == "wall" else "วิ่งในผนัง", r["opening"] or "–", r["seal"] or "–", r["status"],
              " / ".join(n for n in ("ห้ามเจาะก่อนวิศวกรอนุมัติ", r["note"]) if n))
    for sheet in book.worksheets[-3:]:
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
    legs, slots = pipe_rows(pipes, spec, register, site), opening_rows(pipes, spec, electrical, scene, hits)
    write_review(book, legs, slots)
    civil = ((source.calc_results or {}).get("civil") or {}).get("civil_v2") or {}
    geometry = spec["architecture_geometry"]
    write_design(
        book,
        pipe_design_rows(with_ground(legs, register),
                         [{"id": f.fixture_id, "type": f.fixture_type, "dn": f.drain_diameter_mm} for f in model.fixtures],
                         {s.segment_id: s.fixture_id for s in model.segments}),
        slab_opening_rows(slots, electrical, geometry, civil), wall_sleeve_rows(slots, geometry, electrical))
