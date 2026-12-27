"""Who can answer each open gap, and which questions the Brief still needs to ask.

The customer chooses products and preferences. A surveyor measures the site. An engineer approves loads,
fixings, protection and capacity. No default here approves engineering work or replaces a customer's answer.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

CLIENT, ENGINEER, SURVEY, SYSTEM, UNKNOWN = "CLIENT", "ENGINEER", "SURVEY", "SYSTEM", "UNKNOWN"
OWNER_TH = {CLIENT: "ลูกค้าเลือก", ENGINEER: "วิศวกรกำหนดหรือรับรอง", SURVEY: "สำรวจหน้างาน",
            SYSTEM: "ระบบเชื่อมหลักฐาน", UNKNOWN: "ยังไม่ทราบผู้ให้ข้อมูล"}

# code: (owners, why it is open)
GAPS: dict[str, tuple[tuple[str, ...], str]] = {
    "FASCIA_CATALOG_PRICE_AND_BOQ_ROUTING_NEEDS_REVIEW": (
        (SYSTEM, CLIENT), "ความยาวเชิงชายยังไม่ผูกกับแถวราคาใน BOQ ของ Run นี้ หรือผูกแล้วไม่ตรงกัน"),
    "FASCIA_MATERIAL_FIXING_NEEDS_ENGINEER_INPUT": (
        (CLIENT, ENGINEER), "ยังไม่ได้เลือกแผ่นเชิงชาย และยังไม่มีรายการคำนวณจุดยึดรับแรงลม"),
    "ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT": (
        (ENGINEER, SURVEY), "ยังไม่มีสถิติฝนในพื้นที่ กำลังรับน้ำของจุดปลายทาง และจุดต่อท่อระบายสาธารณะ"),
    "ROOF_FOOTPRINT_ENVELOPE_NEEDS_ENGINEER_INPUT": (
        (SYSTEM, ENGINEER), "กรอบหลังคาได้จากแนวผนัง ยังไม่ได้พิสูจน์ว่ามุมรับอยู่บนเสาทุกจุด"),
    "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT": (
        (ENGINEER,), "ยังไม่มีการรับรองหน้าตัด แรงลม จุดต่อ และจุดยึดของโครงหลังคา"),
    "SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT": (
        (CLIENT, SYSTEM), "ยังไม่มีชนิดแผ่น โครงคร่าว และระดับท้องฝ้าชายคาในแบบของ Run นี้"),
    "ARCH_STAIR_DETAIL_SOURCE_GAP": (
        (CLIENT, ENGINEER), "ยังไม่มีแบบราวกันตก วัสดุผิว และการตรวจช่องเปิดพื้นของบันได"),
    "stair_coordination_source_gap": (
        (ENGINEER,), "บันไดยังไม่ผ่านการประสานทางเข้า รูปตัด ราวกันตก และโครงสร้าง"),
    "SANITARY_ROUTE_TAKEOFF_SOURCE_GAP": (
        (SYSTEM,), "แนวท่อ XYZ ทะเบียนวัด และ BOQ ของ Run นี้ยังเชื่อมกันไม่ครบทุกเส้น"),
    "SANITARY_FIXTURE_HOST_SOURCE_GAP": (
        (CLIENT, ENGINEER), "ยังไม่ได้เลือกรุ่นสุขภัณฑ์ จึงยังไม่ทราบผนังหรือพื้นที่ใช้ยึด"),
    "SANITARY_FIXTURE_OUTLET_SOURCE_GAP": (
        (CLIENT, ENGINEER), "จุดต่อในแบบเป็นจุดอ้างอิง ตำแหน่งทางออกจริงขึ้นกับรุ่นสุขภัณฑ์"),
    "SANITARY_FIXTURE_INSTALLATION_CLEARANCE_GAP": (
        (CLIENT, ENGINEER), "ระยะติดตั้งต้องตรวจกับขนาดรุ่นจริง วงเปิดประตู และเขตอาบน้ำ"),
    "STRUCTURAL_PRELIMINARY_ONLY": (
        (ENGINEER, SURVEY), "งานโครงสร้างเป็นแบบเบื้องต้น ต้องมีผลสำรวจดินและวิศวกรรับรอง"),
    "ROOF_DRAFT_DESIGN_ENGINEER_REVIEW": (
        (ENGINEER, SURVEY, CLIENT), "มีแบบร่างหลังคาแล้ว รอตรวจแรงลม จุดต่อ คานรับ ฝนในพื้นที่ และข้อมูลสินค้า"),
    "ELECTRICAL_SERVICE_MAIN_BREAKER_TYPE_GAP": ((ENGINEER,), "ยังไม่ได้กำหนดชนิดเมนเบรกเกอร์"),
    "ELECTRICAL_SERVICE_MAIN_BREAKER_POLES_GAP": ((ENGINEER,), "ยังไม่ได้กำหนดจำนวนขั้วเมนเบรกเกอร์"),
    "ELECTRICAL_PANEL_BUS_RATING_A_GAP": ((ENGINEER,), "ยังไม่ได้กำหนดพิกัดบัสบาร์"),
    "ELECTRICAL_PANEL_USABLE_WAYS_GAP": ((ENGINEER,), "ยังไม่ทราบจำนวนช่องใช้งานของตู้ที่เลือก"),
    "ELECTRICAL_PANEL_MODULE_CAPACITY_GAP": ((ENGINEER,), "ยังไม่ทราบความจุโมดูลของตู้ที่เลือก"),
    "ELECTRICAL_PANEL_WAY_LAYOUT_GAP": ((ENGINEER,), "ยังไม่มีผังอุปกรณ์จริงภายในตู้"),
}
_ROOF = ("FASCIA_CATALOG_PRICE_AND_BOQ_ROUTING_NEEDS_REVIEW", "FASCIA_MATERIAL_FIXING_NEEDS_ENGINEER_INPUT",
         "ROOF_DRAFT_DESIGN_ENGINEER_REVIEW")
_FIXTURE = ("SANITARY_FIXTURE_HOST_SOURCE_GAP", "SANITARY_FIXTURE_OUTLET_SOURCE_GAP",
            "SANITARY_FIXTURE_INSTALLATION_CLEARANCE_GAP")

# `path` is an existing Brief field. None means that the Brief cannot record the answer yet.
QUESTIONS: tuple[dict[str, Any], ...] = (
    {"id": "roof_covering", "path": "roof.material", "codes": ("ROOF_DRAFT_DESIGN_ENGINEER_REVIEW", "ROOF_STRUCTURE_NEEDS_ENGINEER_INPUT"),
     "question": "ต้องการวัสดุมุงหลังคาแบบใด เมทัลชีท กระเบื้องคอนกรีต หรือกระเบื้องดินเผา",
     "assumed": "metal_sheet", "unit": "", "source": "SCAFFOLD-ROOF-PRELIM-INPUT/1",
     "reason": "ค่าตั้งต้นของแบบร่างเมื่อลูกค้ายังไม่เลือก"},
    {"id": "eave_boards", "path": None, "codes": (*_ROOF, "SOFFIT_ASSEMBLY_NEEDS_ENGINEER_INPUT"),
     "question": "ต้องการวัสดุและสีของเชิงชายกับฝ้าชายคาแบบใด",
     "assumed": "ARCH-FASCIA-8 / ARCH-SOFFIT-V3", "unit": "", "source": "thai-preliminary-2026-q2.json",
     "reason": "ใช้รายการราคาอ้างอิงเพื่อประมาณการ ยังไม่ใช่สินค้าที่เลือก"},
    {"id": "sanitary_products", "path": None, "codes": _FIXTURE,
     "question": "เลือกยี่ห้อ รุ่น และสีของโถสุขภัณฑ์ อ่างล้างหน้า ฝักบัว ซิงก์ และตะแกรงน้ำทิ้งแล้วหรือยัง ถ้ามีโปรดแนบรหัสรุ่นและแบบติดตั้งของผู้ผลิต",
     "assumed": "ขนาดกรอบมาตรฐาน", "unit": "", "source": "SCAFFOLD-SAN-PRELIM-FOOTPRINT/1",
     "reason": "ใช้วางผังเท่านั้น ไม่ยืนยันจุดต่อและระยะติดตั้งของรุ่นจริง"},
    {"id": "stair_finish", "path": None, "codes": ("ARCH_STAIR_DETAIL_SOURCE_GAP",),
     "question": "ต้องการวัสดุผิวบันไดและรูปแบบราวกันตกแบบใด",
     "assumed": None, "unit": "", "source": None, "reason": "ไม่มีค่าตั้งต้นที่มีแหล่งอ้างอิง"},
    {"id": "vehicle_height", "path": "program.parking_vehicle_height_m", "codes": (),
     "question": "ใช้รถรุ่นใด และความสูงรวมรถพร้อมอุปกรณ์บนหลังคากี่เมตร",
     "assumed": 1.455, "unit": "m",
     "source": "https://www.toyota.co.th/media/product/series/download/Catalog_Corolla_Altis_2023.pdf#page=10",
     "reason": "แบบร่างเทียบกับรถเก๋ง Corolla Altis 2023 เมื่อยังไม่ระบุรถ รถ SUV หรือกระบะสูงกว่านี้"},
    {"id": "region", "path": "program.region_code", "codes": ("ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT", "STRUCTURAL_PRELIMINARY_ONLY"),
     "question": "บ้านอยู่ภาคใด เพื่อเลือกตัวคูณราคาและค่าดินเบื้องต้น",
     "assumed": "central_bkk", "unit": "", "source": "boq_budget.build_budget",
     "reason": "ใช้ตัวคูณราคากลางของกรุงเทพฯ เมื่อยังไม่ระบุภาค"},
    {"id": "province", "path": "site.province", "codes": ("ROOF_DRAINAGE_NEEDS_ENGINEER_INPUT", "STRUCTURAL_PRELIMINARY_ONLY",
                                                          "ROOF_DRAFT_DESIGN_ENGINEER_REVIEW"),
     "question": "บ้านอยู่จังหวัดและอำเภอใด เพื่อให้วิศวกรเลือกข้อมูลฝน ลม และดินของพื้นที่",
     "assumed": "กรุงเทพมหานคร", "unit": "", "source": "มยผ. 1311-50 ตารางที่ ก-1",
     "reason": "ใช้เลือกแรงลม ฝน และภาคเบื้องต้น เป็นที่ตั้งอ้างอิงที่เจ้าของเลือก ไม่ใช่ผลสำรวจ แผ่นดินไหวใช้ค่าสูงสุดของจังหวัด ดินยังรอข้อมูลพื้นที่"},
    {"id": "quotation", "path": None, "codes": ("FASCIA_CATALOG_PRICE_AND_BOQ_ROUTING_NEEDS_REVIEW", "SANITARY_ROUTE_TAKEOFF_SOURCE_GAP"),
     "question": "มีใบเสนอราคาจากร้านหรือผู้รับเหมาแล้วหรือยัง ถ้ามีโปรดแนบพร้อมวันที่และเงื่อนไขภาษี",
     "assumed": "ราคาอ้างอิง", "unit": "", "source": "spec_json.boq_budget",
     "reason": "ราคาอ้างอิงใช้ประมาณการ ไม่ใช่ราคาโครงการ"},
)
ALWAYS_ASK = {"vehicle_height"}


def gap_owner(code: str) -> tuple[tuple[str, ...], str | None]:
    """Unknown codes stay unknown. Their owner is never guessed from the name."""
    return GAPS.get(code, ((UNKNOWN,), None))


def customer_answer(spec: Mapping[str, Any], path: str | None) -> Any:
    """Return a value the customer or engineer supplied. A stored default is not an answer."""
    if path is None:
        return None
    fields = (spec.get("brief_configuration") or {}).get("fields") or {}
    row = fields.get(path)
    if isinstance(row, Mapping) and row.get("source") in {"card", "text"} and row.get("value") is not None:
        return row["value"]
    section, name = path.split(".")
    group = spec.get(section)
    leaf = group.get(name) if isinstance(group, Mapping) else None
    if isinstance(leaf, Mapping) and leaf.get("source") in {"user", "engineer"} and leaf.get("value") is not None:
        return leaf["value"]
    return None


def brief_questions(open_codes: Iterable[str], spec: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Ask only what is still missing and still affects an open gap."""
    codes = set(open_codes)
    rows = []
    for item in QUESTIONS:
        related = sorted(codes.intersection(item["codes"]))
        if not related and item["id"] not in ALWAYS_ASK:
            continue
        if customer_answer(spec, item["path"]) is not None:
            continue
        has_default = item["assumed"] is not None
        rows.append({
            "id": item["id"], "question": item["question"], "brief_path": item["path"],
            "brief_status": "FIELD_EXISTS" if item["path"] else "FIELD_MISSING", "codes": related,
            "assumption": {"status": "ASSUMED" if has_default else "NO_DEFAULT", "value": item["assumed"],
                           "unit": item["unit"], "source": item["source"], "reason": item["reason"]},
        })
    return rows
