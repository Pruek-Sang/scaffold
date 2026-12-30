"""General construction requirements of one Run, printed behind the finish sheets of A-11.

Every value comes from the frozen Run or from the bill of the same Run. A value that the Run does not hold is
printed as open, and no standard clause is named, because none was checked against its full text.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from app.services.generators.base import GeneratorInput
from app.services.generators.pdf_design_system import (
    draw_go_eng_hybrid_sheet_chrome, draw_go_eng_panel_notes, draw_go_eng_panel_table,
    fit_go_eng_panel_table_rows, short_audit_ref,
)
from app.services.generators.pdf_fonts import get_pdf_font_name
from app.services.generators.structural_basis_register import cover_rows, material_rows

Row = dict[str, Any]

DRAWN = "ค่าจากแบบ"
ASSUMED = "สมมติ · HOLD"
OPEN = "รอข้อมูล · HOLD"
HEADERS = ("เรื่อง", "ข้อกำหนดของบ้านหลังนี้", "สถานะ", "ดูแผ่น")
RATIOS = (0.235, 0.40, 0.165, 0.20)
NOTES = [
    "อ่านค่าจากข้อมูลชุดเดียวกับแบบและ BOQ เปลี่ยนวัสดุหรือขนาดแล้วต้องออกเอกสารใหม่ทั้งชุด",
    "ค่าจากแบบ คือค่าที่วัดหรือคำนวณในแบบร่างนี้ ยังไม่มีวิศวกรรับรอง",
    "สมมติ คือค่าตั้งต้นหรือวัสดุเทียบราคา ต้องยืนยันก่อนสั่งซื้อ",
    "รอข้อมูล คือยังไม่มีค่าในชุดนี้ ผู้ออกแบบต้องกำหนดก่อนทำงานส่วนนั้น",
    "แผ่นนี้ไม่อ้างเลขข้อมาตรฐาน ต้องตรวจกับมาตรฐานฉบับเต็มก่อนใช้",
    "ถ้าแบบ รายการคำนวณ และ BOQ ไม่ตรงกัน ให้หยุดงานส่วนนั้นและถามผู้ออกแบบ",
    "PRELIMINARY / NOT FOR CONSTRUCTION · Engineering HOLD",
]
_WALLS = {"brick_plaster": "ผนังก่ออิฐฉาบปูน"}
# The bill row says where the work stands, so the sheet keeps the material only.
_NAMES = {"SEAL-CEMENT-2MM": "กันซึมใต้กระเบื้อง พับขอบ", "GUARD-SS304-BARS": "สเตนเลส ซี่ตั้ง",
          "GUARD-LAMINATED": "กระจกลามิเนต เสาสเตนเลส"}
# Pressure class of the priced PPR rows, as named in public-th-fy2570.json.
_PIPE_CLASS = {"CMU-H": "PPR PN10", "CMU-1": "PPR PN10"}
_LOADS = {
    "lighting": "แสงสว่าง", "receptacle": "เต้ารับ", "air_conditioner": "เครื่องปรับอากาศ",
    "water_heater": "เครื่องทำน้ำร้อน", "ventilation_fan": "พัดลมระบายอากาศ", "pump": "ปั๊มน้ำ",
}
_PIPES = {
    "supply_cold": "ท่อน้ำดี", "supply_hot": "ท่อน้ำร้อน", "drainage": "ท่อน้ำทิ้งและโสโครก", "vent": "ท่ออากาศ",
}


def _value(raw: Any) -> Any:
    return raw.get("value") if isinstance(raw, dict) else raw


def _join(values: Iterable[Any]) -> str:
    return ", ".join(dict.fromkeys(str(v) for v in values if v not in (None, "")))


def _numbers(values: Iterable[Any]) -> str:
    return ", ".join(f"{v:g}" for v in sorted({float(v) for v in values}))


def _fitted(text: str, width: float, size: float) -> str:
    """Let a word that is wider than its column continue on the next line, never inside a Thai syllable cluster."""
    font, words = get_pdf_font_name(), []
    for word in text.split():
        while stringWidth(word, font, size) > width:
            fits = max(n for n in range(1, len(word)) if n == 1 or stringWidth(word[:n], font, size) <= width)
            cut = next((n for n in range(fits, 0, -1) if word[n - 1] in "/,-"), 0)
            if not cut:
                # A mark above or below stays with its consonant, and a leading vowel stays with the next one.
                cut = next((n for n in range(fits, 1, -1) if not unicodedata.combining(word[n])
                            and unicodedata.category(word[n]) != "Mn" and word[n] not in "ะาำๆฯ"
                            and word[n - 1] not in "เแโใไ"), fits)
            words.append(word[:cut])
            word = word[cut:]
        words.append(word)
    return " ".join(words)


def _structure(civil: Row, roof_register: Any) -> list[tuple[str, str, str, str]]:
    if not (civil.get("profile") or {}).get("materials"):
        return [("งานโครงสร้าง", "ไม่มีผลออกแบบในชุดนี้", OPEN, "C4")]
    # The source column of the shared rows names standards, so it stays on STR-CALC.
    rows = [(name, text, ASSUMED, sheets) for name, text, _source, sheets in material_rows(civil, roof_register)]
    rows += [(f"ระยะหุ้ม {name}", f"{cover} มม.", ASSUMED, sheets) for name, cover, sheets in cover_rows(civil)]
    soil = civil["profile"].get("soil") or {}
    if soil.get("allowable_bearing_kpa") is not None:
        rows.append(("ดินรับน้ำหนัก", f"{float(soil['allowable_bearing_kpa']):g} kPa "
                     + ("ต้องเจาะสำรวจดิน" if soil.get("soil_test_required", True) else "ตามที่ผู้ใช้แจ้ง"),
                     ASSUMED, "C4, STR-CALC"))
    piles = [f for f in civil.get("foundations") or [] if f.get("pile_count")]
    if piles:
        loads = _numbers(f["pile_safe_load_kn"] for f in piles if f.get("pile_safe_load_kn"))
        rows.append(("เสาเข็ม", f"{sum(int(f['pile_count']) for f in piles)} ต้น"
                     + (f" รับน้ำหนักต้นละ {loads} kN" if loads else "") + " ชนิดและความยาวรอผลเจาะดิน",
                     ASSUMED, "C4, STR-CALC"))
    return [*rows, ("ส่วนผสม ทดสอบ บ่ม และถอดแบบ", "ยังไม่กำหนด วิศวกรต้องกำหนดก่อนเทคอนกรีต", OPEN, "STR-CALC")]


def _finishes(spec: Row, geometry: Row, items: list[Row], budget: Row, openings: list[Row],
              ) -> list[tuple[str, str, str, str]]:
    rows = []
    kind = _value(spec.get("wall_type"))
    thickness = _numbers(1000 * float(w["thickness_m"]) for w in geometry.get("walls") or [] if w.get("thickness_m"))
    if kind or thickness:
        rows.append(("ผนัง", " ".join(filter(None, (_WALLS.get(str(kind), str(kind or "")),
                                                     f"หนาในแบบ {thickness} มม." if thickness else ""))),
                     ASSUMED, "FLR-PLAN-PDF, A6"))
    floors: dict[str, str] = {}
    for item in items:
        if str(item.get("quantity_evidence_id")).startswith("boq.floor_finish."):
            use, _, name = str(item.get("description") or "").removeprefix("วัสดุปูพื้น ").partition(" · ")
            if name:
                floors.setdefault(use, name.split(" · ")[0])
    rows += [(f"พื้น {use}", name, ASSUMED, "A-11, BOQ-ARCH") for use, name in sorted(floors.items())]
    named = budget.get("items") or []
    parts = {"dry_cf1": "ห้องแห้ง", "humid_cf1m": "ห้องชื้น", "exterior": "ภายนอก"}
    for key, part in ((budget.get("pricing_summary") or {}).get("ceiling_split") or {}).items():
        if isinstance(part, dict) and part.get("code"):
            source = str(part.get("source") or "").split(" · ")
            rows.append((f"ฝ้า {parts.get(key, key)}", source[1].split(" (")[0] if len(source) > 1 else str(part["code"]),
                         ASSUMED, "E3, BOQ-ARCH"))
    for label, prefix, sheets in (("ผิวผนัง", "finish.wall.", "A2, A-11"), ("วัสดุมุงหลังคา", "finish.roof.", "A7"),
                                  ("ฝ้าชายคา", "soffit.", "A7"), ("เชิงชาย", "fascia.", "A7"),
                                  ("กันซึมระเบียง", "unbilled.terrace_seal", "A-11"),
                                  ("ราวกันตก", "unbilled.guard_", "A-11")):
        # What the bill was priced with. The name of the bill row says the place, its basis says the material.
        texts = _join(_NAMES.get(r["code"], r["name"]) if prefix.startswith("unbilled")
                      else r["basis"] if prefix.startswith("finish") else str(r["source"]).split(" / ")[0]
                      for r in named if str(r["ref"]).startswith(prefix))
        if texts:
            rows.append((label, texts, ASSUMED, f"{sheets}, BOQ-ARCH"))
    specs: dict[str, list[str]] = defaultdict(list)
    for group in openings:
        specs[str(group["spec_th"])].append(str(group["code"]))
    rows += [(f"บาน {_join(codes)}", text, ASSUMED, "A-11, BOQ-DW") for text, codes in specs.items()]
    return rows or [("วัสดุและผิว", "ไม่มีรายการในชุดนี้", OPEN, "BOQ-ARCH")]


def _electrical(data: GeneratorInput) -> list[tuple[str, str, str, str]]:
    electrical = (data.calc_results or {}).get("electrical") or {}
    if not electrical.get("circuits"):
        return [("งานไฟฟ้า", "ไม่มีผลออกแบบในชุดนี้", OPEN, "SLD")]
    from app.services.generators.electrical_models import build_electrical_models

    # The same model as SLD and LOAD-SCHEDULE, never the general defaults of the project specification.
    topology, _schedule = build_electrical_models(data)
    rows = [("ระบบไฟและเมน", f"{topology.service_type} มิเตอร์ {topology.meter_label.removeprefix('Meter ')} เมน {topology.main_breaker_a:g} A",
             DRAWN, "SLD, LOAD-SCHEDULE")]
    groups: dict[str, dict[tuple[Any, ...], int]] = defaultdict(lambda: defaultdict(int))
    for c in topology.circuits:
        groups[c.load_type][(c.breaker_display_type, c.breaker_a, c.wire_size_mm2, c.conduit_label)] += 1
    for kind, variants in groups.items():
        rows.append((f"วงจร {_LOADS.get(kind, kind.replace('_', ' '))}", " / ".join(
            f"{count} วงจร {breaker} {amps:g} A สาย {wire:g} ตร.มม. ท่อ {conduit}"
            for (breaker, amps, wire, conduit), count in sorted(variants.items(), key=lambda row: str(row[0]))),
            DRAWN, "SLD, LOAD-SCHEDULE"))
    bare = [c.circuit_id for c in topology.circuits if not c.requires_rcd]
    rows.append(("ป้องกันไฟดูด", f"มี {len(topology.circuits) - len(bare)} จาก {len(topology.circuits)} วงจร"
                 + (f" ไม่มี {_join(bare)}" if bare else ""), DRAWN, "SLD"))
    if surge := electrical.get("surge_protection"):
        rows.append(("กันไฟกระชาก", f"{surge['type']} {surge['name']} รอยืนยันรุ่น", ASSUMED, "SLD"))
    ground = topology.grounding
    limit = ground.get("earth_resistance_ohm")
    rows.append(("สายดินและหลักดิน", f"{ground['system']} {ground['earth_electrode']}"
                 + ("" if limit is None else f" ไม่เกิน {limit:g} โอห์ม") + " รอวัดดินหน้างาน", ASSUMED, "SLD"))
    return [*rows, ("ทดสอบก่อนจ่ายไฟ", "ยังไม่กำหนดรายการและเกณฑ์ วิศวกรไฟฟ้าต้องกำหนด", OPEN, "SLD")]


def _plumbing(data: GeneratorInput, budget: Row) -> list[tuple[str, str, str, str]]:
    routes = list(data.dxf_composition.routes) if data.dxf_composition is not None else []
    grouped: dict[tuple[str, str], list[Any]] = defaultdict(list)
    for route in routes:
        grouped[str(route.route_type), str(route.material or "ไม่ระบุวัสดุ")].append(route)
    rows = []
    for (kind, material), group in sorted(grouped.items()):
        slopes = _numbers(r.slope_percent for r in group if r.slope_percent)
        rows.append((_PIPES.get(kind, kind.replace("_", " ")),
                     f"{material} DN {_numbers(r.diameter_mm for r in group)} มม."
                     + (f" ความลาด {slopes}%" if slopes else ""), DRAWN, "PIPE-LAYOUT"))
    if not rows:
        rows.append(("งานประปา", "ไม่มีแนวท่อในชุดนี้", OPEN, "PIPE-LAYOUT"))
    ids = {str(r.source_route_id) for r in routes}
    priced = budget.get("items") or []
    classes = _join(_PIPE_CLASS.get(r["code"]) or "PVC " + " ".join(re.findall(r"Class [\d.]+", str(r["source"])))
                    for r in priced if str(r["ref"]) in ids and (r["code"] in _PIPE_CLASS or "Class" in str(r["source"])))
    rows.append(("ชั้นคุณภาพท่อ", "แบบยังไม่กำหนด" + (f" BOQ เทียบราคาจาก {classes}" if classes else ""), OPEN, "BOQ-SAN"))
    sanitary = (data.calc_results or {}).get("sanitary") or {}
    for label, key, size in (("ถังน้ำ", "tank", "recommended_tank_l"), ("ถังบำบัด", "septic", "recommended_size_l")):
        tank = sanitary.get(key) or {}
        if tank.get(size):
            rows.append((label, f"{float(tank[size]):g} ลิตร {int(tank.get('tank_count') or 1)} ถัง", ASSUMED, "PIPE-LAYOUT, PUMP-CALC"))
    return [*rows, ("ทดสอบแรงดันและรั่วซึม", "ยังไม่กำหนดแรงดันและเวลาทดสอบ วิศวกรต้องกำหนดก่อนปิดท่อ", OPEN, "PIPE-LAYOUT")]


def requirement_sections(data: GeneratorInput, openings: list[Row]) -> list[Row]:
    """The rows of the sheet. Empty for an input without a frozen house."""
    spec, calc = data.spec_json or {}, data.calc_results or {}
    geometry = spec.get("architecture_geometry") or {}
    if data.dxf_composition is None or not geometry.get("floors"):
        return []
    budget = spec.get("boq_budget") or {}
    items = (calc.get("boq") or {}).get("items") or []
    return [
        {"title": "1 งานโครงสร้าง", "rows": _structure((calc.get("civil") or {}).get("civil_v2") or {},
                                                          (calc.get("architecture") or {}).get("roof_parameter_register"))},
        {"title": "2 ผนัง ผิว และช่องเปิด", "rows": _finishes(spec, geometry, items, budget, openings)},
        {"title": "3 งานไฟฟ้า", "rows": _electrical(data)},
        {"title": "4 งานประปาและสุขาภิบาล", "rows": _plumbing(data, budget)},
    ]


def draw_requirement_sheets(c: Canvas, size: tuple[float, float], audit: str, sections: list[Row], *, first_page: int,
                            project_name: str | None, project_code: str | None) -> list[Row]:
    """Flow every row through two columns per page. No row is cut and the type size stays."""
    pages: list[Row] = []
    columns: list[tuple[float, float, float, float]] = []
    typo: Any = None
    top = 0.0

    def column() -> tuple[float, float, float, float]:
        nonlocal typo, top
        if not columns:
            page = first_page + len(pages)
            c.showPage()
            plan, side, typo = draw_go_eng_hybrid_sheet_chrome(
                c, *size, project_name=project_name or project_code or "SCAFFOLD PROJECT", project_code=project_code or "-",
                drawing_title_th="ข้อกำหนดก่อสร้างทั่วไป", drawing_title_en="GENERAL CONSTRUCTION REQUIREMENTS",
                scale_text="NTS", sheet_no=f"A-11/{page}", sheet_tag="A3L", status_text="PRELIMINARY / REVIEW",
                short_ref=short_audit_ref(audit), plan_width_ratio=0.5)
            columns.extend((plan, side))
            pages.append({"page": page, "rows": []})
        box = columns.pop(0)
        top = box[1] + box[3]
        return box

    x, y, width, _height = column()
    for section in sections:
        size_pt = max(typo.body, typo.min_label)
        left = [(row, tuple(_fitted(cell, width * ratio / sum(RATIOS) - 7, size_pt)
                            for cell, ratio in zip(row, RATIOS, strict=True))) for row in section["rows"]]
        title = section["title"]
        while left:
            count = fit_go_eng_panel_table_rows([cells for _, cells in left], width=width, height=top - y, col_ratios=RATIOS, typo=typo,
                                                section_title=title)
            # Never leave a heading with a single row at the foot of a column.
            if count < min(2, len(left)):
                if top == y + _height:
                    raise ValueError(f"{title}: requirement does not fit an empty column")
                x, y, width, _height = column()
                continue
            top = draw_go_eng_panel_table(c, x, top, width, section_title=title, headers=HEADERS, rows=[cells for _, cells in left[:count]],
                                          col_ratios=RATIOS, typo=typo, min_y=y, require_complete=True)
            pages[-1]["rows"] += [{"section": section["title"], "item": r[0], "text": r[1], "status": r[2], "sheets": r[3]}
                                  for r, _ in left[:count]]
            left, title = left[count:], f"{section['title']} (ต่อ)"
    left_notes = list(NOTES)
    while left_notes:
        spill: list[str] = []
        draw_go_eng_panel_notes(c, x, top - 2 * mm, width, section_title="การอ่านแผ่นนี้", notes=left_notes, typo=typo,
                                font_size=typo.body, min_y=y, spill=spill)
        if len(spill) == len(left_notes) and top == y + _height:
            raise ValueError("Requirement notes do not fit an empty column")
        left_notes = spill
        if left_notes:
            x, y, width, _height = column()
    return pages
