"""Materials, loads and open items of the frozen Civil V2 result, worded once for STR-CALC and C3 (BIM124 B15B).

Every value is read from the frozen result. Nothing is calculated or replaced here.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from app.services.calculators.civil_v2.rc_detailing import MAX_HOOK_SIDE_MM, short_hooks
from app.services.calculators.sway_review import lateral_verdict_text
from app.services.generators.pdf_design_system import humanize_room_type

Row = list[str]

MATERIAL_HEADERS: Row = ["วัสดุ (Material)", "ค่าที่ใช้ในรอบนี้", "อ้างอิง", "ใช้ในแผ่น"]
COVER_HEADERS: Row = ["ส่วนโครงสร้าง", "ระยะหุ้ม (มม.)", "ใช้ในแผ่น"]
FLOOR_LOAD_HEADERS: Row = ["ห้อง (Civil V2)", "D (kN/m²)", "L (kN/m²)", "ที่รองรับ"]
ROOF_LOAD_HEADERS: Row = ["ผืนหลังคา", "D วัสดุมุง", "D อุปกรณ์", "Lr", "ลมกด", "ลมยก"]
PENDING_HEADERS: Row = ["เรื่อง", "สถานะในรอบนี้", "แผ่นที่ต้องแก้เมื่อได้ข้อมูล"]

_COVERS = {
    "footing_earth": ("ฐานรากที่หล่อติดดิน", "C4, REBAR-SCHEDULE"),
    "grade_beam_formed": ("คานคอดิน มีแบบหล่อ", "C4"),
    "beam_column": ("คานและเสา", "C4"),
    "slab": ("พื้น", "C4"),
}
_SOIL = {
    "profile_assumed": "ค่าสมมติ ยังไม่มีผลเจาะสำรวจ",
    "user_specified": "ผู้ใช้ระบุ ยังไม่มีผลเจาะสำรวจ",
    "site_verified": "ผู้ใช้แจ้งว่ามีรายงานดินแล้ว",
}


def _roof_checks(civil_v2: Mapping[str, Any]) -> Sequence[Mapping[str, Any]]:
    check = civil_v2.get("roof_purlin_check")
    return (check.get("checks") or []) if isinstance(check, Mapping) else []


def _register_values(register: Any) -> dict[str, Any]:
    rows = ((register or {}).get("policy") or {}).get("rows") or [] if isinstance(register, Mapping) else []
    return {str(row.get("source_field")): row.get("value") for row in rows}


def material_rows(civil_v2: Mapping[str, Any], roof_register: Any = None) -> list[Row]:
    material = civil_v2["profile"]["materials"]
    rows = [
        ["คอนกรีตโครงสร้าง คสล.",
         f"fc' {material['concrete_grade_ksc']:g} KSC ทรงกระบอก = {material['fc_mpa']:.2f} MPa",
         "ACI 318-19 / วสท. 1008-38", "C4, REBAR-SCHEDULE, BOQ-CONC"],
        ["เหล็กเสริมหลัก", f"{material['main_rebar_grade']} fy {material['fy_main_mpa']:g} MPa",
         "มอก. 24-2559", "C4, REBAR-SCHEDULE, BOQ-CONC"],
        ["เหล็กปลอก", f"{material['tie_rebar_grade']} fy {material['fy_tie_mpa']:g} MPa",
         "มอก. 20-2559", "C4, REBAR-SCHEDULE, BOQ-CONC"],
    ]
    steel: dict[str, list[str]] = {}
    for check in _roof_checks(civil_v2):
        grade = check["material"]
        text = f"{check['section_name']} Fy {grade['fy_mpa']:g} / Fu {grade['fu_mpa']:g} MPa"
        plane = str(check.get("plane_label") or check["roof_family"])
        if plane not in steel.setdefault(text, []):
            steel[text].append(plane)
    rows += [[f"แปหลังคา {', '.join(planes)}", text, "ค่าสมมติ ต้องมีใบรับรองเหล็ก", "A7"]
             for text, planes in steel.items()]
    values = _register_values(roof_register)
    strength = values.get("material_defaults.concrete_fck_mpa")
    if strength is not None:
        rows.append(["คอนกรีต จุดรองรับหลังคา", f"fc' {float(strength):g} MPa ทรงกระบอก",
                     "ใช้เฉพาะข้อ 7", "STR-CALC ข้อ 7"])
    rows.append(["เสาเอ็นและทับหลัง", "fc' ไม่น้อยกว่า 180 KSC", "รายละเอียดทั่วไป", "A-24"])
    return rows


def cover_rows(civil_v2: Mapping[str, Any]) -> list[Row]:
    covers = civil_v2["profile"]["covers_mm"]
    return [[_COVERS.get(key, (key.replace("_", " "), "-"))[0], f"{float(value):g}",
             _COVERS.get(key, ("", "C4"))[1]] for key, value in covers.items()]


def floor_load_basis(civil_v2: Mapping[str, Any]) -> str:
    """Identify the wall share already contained in D without adding a second weight."""
    rooms = civil_v2["framing"]["room_loads"]
    if any(room.get("provisional_wall_dead_kn") for room in rooms):
        return "D รวมพื้น ผิว งานระบบและค่าเผื่อผนังรายห้อง ไม่รวมคาน"
    if rooms and all(room.get("partition_deduplicated") for room in rooms):
        return "D รวมพื้น ผิว งานระบบ แยกผนังที่ลงคานและน้ำหนักคาน"
    return "D รวมพื้น ผิว งานระบบและค่าเผื่อผนังถ้ามี ไม่รวมคาน"


def floor_load_rows(civil_v2: Mapping[str, Any]) -> list[Row]:
    """Keep rows separate when a frozen allowance applies to only some rooms."""
    grouped: dict[tuple[str, float, float, str, float], int] = {}
    for room in civil_v2["framing"]["room_loads"]:
        key = (str(room["room_type"]), float(room["dead_load_kn_m2"]), float(room["live_load_kn_m2"]),
               str(room["support_path"]), float(room.get("provisional_wall_dead_kn") or 0.0))
        grouped[key] = grouped.get(key, 0) + 1
    return [[f"{humanize_room_type(kind)} · {count} ห้อง" + (f" · ผนัง {wall:g} kN/ห้อง" if wall else ""),
             f"{dead:.3f}", f"{live:.3f}",
             "พื้นวางบนดิน" if path == "slab_on_ground" else "พื้นถ่ายลงคาน"]
            for (kind, dead, live, path, wall), count in sorted(grouped.items())]


def roof_load_rows(civil_v2: Mapping[str, Any] | None) -> list[Row]:
    """The surface loads each roof plane was checked with."""
    rows: dict[str, Row] = {}
    for check in _roof_checks(civil_v2 or {}):
        loads = check["loads"]
        rows.setdefault(str(check["roof_plane_id"]), [
            str(check.get("plane_label") or check["roof_family"]),
            f"{float(loads['dead_kpa']):.2f}", f"{float(loads.get('permanent_equipment_kpa') or 0):.2f}",
            f"{float(loads['live_kpa']):.2f}", f"{float(loads['wind_down_kpa']):.2f}",
            f"{float(loads['wind_uplift_kpa']):.2f}",
        ])
    return sorted(rows.values())


def laps_billed(civil_v2: Mapping[str, Any]) -> bool:
    """Whether the bar takeoff of this Run already holds the lap and development lengths."""
    return bool((civil_v2.get("rebar_takeoff") or {}).get("bar_length_basis"))


_OPEN_SEISMIC = {"NEEDS_SITE_DATA", "PENDING", "None", ""}


def _seismic_text(reference: Any) -> str:
    """Name the province and its reference values, for a Run whose frame was not checked against them."""
    if not isinstance(reference, Mapping):
        return "ยังไม่ได้คำนวณ รอจังหวัดและชั้นดิน"
    place = str(reference["province"])
    if reference["basin"] == "ALL":
        return f"ยังไม่ได้คำนวณ {place} ใช้สเปกตรัมแอ่งกรุงเทพ รอวิศวกร"
    values = (f"ยังไม่ได้คำนวณ {place} Ss ไม่เกิน {reference['ss_max_g']:g} g S1 ไม่เกิน {reference['s1_max_g']:g} g "
              f"SDS ไม่เกิน {reference['sds_max_g']:g} g ชั้นดิน D สมมติ")
    if reference["basin"] == "PART":
        return values + " บางอำเภออยู่ในแอ่งกรุงเทพ รออำเภอและวิศวกร"
    if reference["low_seismic_house_exemption"]:
        return values + " รอวิศวกรยืนยันข้อยกเว้นบ้านเดี่ยวไม่เกิน 2 ชั้น"
    return values + " ต้องวิเคราะห์แรงด้านข้างหรือให้วิศวกรยืนยันข้อยกเว้น"


def seismic_basis_text(seismic: Mapping[str, Any]) -> str:
    """One line on the seismic basis of this Run: calculated, exempt or still open."""
    status, place = str(seismic.get("status")), str(seismic.get("province") or "ค่าที่ระบุ")
    reference = seismic.get("site_reference") or {}
    if status in {"EXEMPT_LOW_RISE_HOUSE", "CATEGORY_A_NOT_REQUIRED"}:
        why = ("บ้านเดี่ยวไม่เกิน 2 ชั้น ได้รับยกเว้นตาม มยผ. 1301/1302-61 ข้อ 1.1.2.3" if status == "EXEMPT_LOW_RISE_HOUSE"
               else "ประเภท ก ไม่ต้องออกแบบต้านแผ่นดินไหว")
        return f"{place} SDS ไม่เกิน {float(reference['sds_max_g']):g} g ประเภท {reference['design_category']} {why} รอวิศวกรยืนยัน"
    if status in _OPEN_SEISMIC or seismic.get("sds_g") is None:
        return _seismic_text(seismic.get("site_reference"))
    basis = "ค่าสูงสุดของจังหวัด ชั้นดิน D สมมติ รออำเภอ ผลเจาะดิน และวิศวกร" if reference else "ค่าที่ระบุ รอวิศวกรยืนยัน"
    return f"คำนวณแรงด้านข้างเบื้องต้นแล้ว {place} SDS {float(seismic['sds_g']):g} g · {basis}"


def lateral_rows(civil_v2: Mapping[str, Any]) -> list[Row]:
    """Wind and seismic result of the whole frame. Empty for a Run made before the analysis existed."""
    record = civil_v2.get("lateral_analysis") or {}
    wind, quake = record.get("wind") or {}, record.get("seismic") or {}
    if not wind:
        return []
    rows = [["แรงลมด้านข้างทั้งหลัง", f"{wind['pressure_kpa']:.2f} kPa · X {wind['base_shear_x_kn']:.2f} kN · Y {wind['base_shear_y_kn']:.2f} kN"]]
    if quake.get("applied"):
        rows += [
            ["แรงเฉือนที่ฐานจากแผ่นดินไหว V", f"{quake['base_shear_kn']:.2f} kN = Cs {quake['cs']:.4f} x W {quake['effective_weight_kn']:.2f} kN"],
            ["SDS / SD1 / ประเภท", f"{quake['sds_g']:g} g / {quake['sd1_g']:g} g / {quake['design_category']}"],
            ["R / Ω0 / Cd / I", f"{quake['response_factor']:g} / {quake['overstrength']:g} / {quake['deflection_factor']:g} / {quake['importance']:g}"],
            ["ทิศทางและตัวคูณกำลังองค์อาคาร", f"{quake['directions']} · x{quake['member_factor']:g}"],
        ]
    slide = record.get("sliding")
    if slide:
        verdict = {True: "ผ่าน", False: "ไม่ผ่าน", None: "รอกำลังด้านข้างของเสาเข็ม"}[slide["passed"]]
        rows.append(["การไถลของฐานราก", f"ต้องการ {max(slide['wind_kn'], slide['seismic_kn']):.2f} kN · ต้านได้ {slide['capacity_kn']:.2f} kN · {verdict}"])
    rows.append(["ผลตรวจรวม", lateral_verdict_text(record)])
    return rows


def pending_rows(civil_v2: Mapping[str, Any], roof_register: Any = None) -> list[Row]:
    profile = civil_v2["profile"]
    soil, material = profile["soil"], profile["materials"]
    rows = []
    status = _SOIL.get(str(soil["source_status"]), str(soil["source_status"]))
    if soil.get("soil_test_required", True):
        rows.append(["กำลังรับน้ำหนักดิน", f"{float(soil['allowable_bearing_kpa']):g} kPa · {status}",
                     "C4, STR-CALC ข้อ 6.2, REBAR-SCHEDULE, BOQ-CONC"])
    rows.append(["แผ่นดินไหว", seismic_basis_text(profile["seismic"]), "C3 ชุด U5 U6, STR-CALC ข้อ 6.1"])
    lateral = civil_v2.get("lateral_analysis") or {}
    if lateral.get("failed"):
        rows.append(["แรงด้านข้าง องค์อาคารที่ไม่ผ่าน", ", ".join(lateral["failed"]), "STR-CALC ข้อ 6.1"])
    rows += [["แรงด้านข้าง", str(gap), "STR-CALC ข้อ 6.1"] for gap in lateral.get("gaps") or ()]
    if hooks := short_hooks(civil_v2):
        held = sorted(str(c["column_label"]) for c in civil_v2["column_designs"] if c.get("hook_side_blocked_mm"))
        ruled = "edge_hook_rule" in profile["framing_policy"]
        named = f" ({', '.join(str(row['code']) for row in hooks)}) " if ruled else ""
        worst = min(hooks, key=lambda row: row["embedment_mm"] / row["required_mm"])
        rows.append(["ปลายงอเหล็กคานในจุดรับ",
                     f"{len(hooks)} คาน{named}ฝังสั้นกว่าระยะที่คำนวณ หนักสุด {worst['code']} DB{worst['size_mm']} "
                     f"มี {worst['embedment_mm']} ต้องการ {worst['required_mm']} มม. "
                     + (f"เสา {', '.join(held)} ขยายไม่ได้เพราะติดช่องเปิด ที่จอดรถ หรือโครงเหล็กหลังคา " if held else "")
                     + (f"เสาอื่นขยายเพื่อปลายงอได้ไม่เกิน {MAX_HOOK_SIDE_MM} มม. " if ruled else "")
                     + "วิศวกรเลือกขยายจุดรับ ลดขนาดเหล็ก หรือแก้รายละเอียดปลาย",
                     "C4 แผ่น S-09-T และ S-17-02, REBAR-SCHEDULE"])
    if "edge_hook_rule" in profile["framing_policy"]:
        rows.append(["ปลอกในจุดต่อที่เสาริม", "ระยะงอเหล็กคานคิดโดยมีปลอกเสาผ่านจุดต่อ ห่างไม่เกิน 8 เท่าของเหล็กคาน "
                     "(ACI 318-19 25.4.3) วิศวกรยืนยันปลอกและระยะหุ้มก่อนใช้", "C4 แผ่น S-09-T และ S-17-02, STR-CALC"])
    if _roof_checks(civil_v2):
        sited = any("Wind: " in str(check["loads"].get("load_source")) for check in _roof_checks(civil_v2))
        rows.append(["แรงลมบนหลังคา", "คำนวณจากจังหวัดอ้างอิง รอที่ตั้งจริงและสภาพโดยรอบ" if sited
                     else "ค่าสมมติ รอที่ตั้งและสภาพโดยรอบ", "A7, C3, STR-CALC ข้อ 6.2"])
    strength = _register_values(roof_register).get("material_defaults.concrete_fck_mpa")
    if strength is not None and abs(float(strength) - float(material["fc_mpa"])) > 0.01:
        rows.append(["คอนกรีต จุดรองรับหลังคา",
                     f"ข้อ 7 ใช้ {float(strength):g} MPa แต่เสาและคานใช้ {float(material['fc_mpa']):.2f} MPa",
                     "STR-CALC ข้อ 7, A7"])
    stairs: dict[float, set[str]] = {}
    for room in civil_v2["framing"]["room_loads"]:
        code = str(room["room_code"])
        identity = f"{code} {room.get('room_name') or ''}".lower()
        if (str(room["room_type"]).lower() in {"stair", "landing"}
                or any(key in identity for key in ("stair", "landing", "บันได", "ชานพัก"))):
            stairs.setdefault(float(room["live_load_kn_m2"]), set()).add(code)
    if stairs:
        applied = ", ".join(f"{', '.join(sorted(names))} {load:g}" for load, names in sorted(stairs.items()))
        rows.append(["น้ำหนักจรโถงและชานบันได",
                     f"{applied} kN/m² · ยืนยันการใช้งานและจุดรองรับ กฎกระทรวง 2566 ข้อ 11 "
                     "กลุ่ม 6 บ้านพักอาศัย บันไดขั้นต่ำ 200 กก./ตร.ม.",
                     "C4, STR-CALC ข้อ 6.2"])
    for room in civil_v2["framing"]["room_loads"]:
        if "minimum_kgf_m2" in room and room["minimum_kgf_m2"] is None:
            rows.append(["ประเภทการใช้งาน", f"{room['room_code']} รอยืนยันกลุ่มตามข้อ 11", "C4, STR-CALC ข้อ 6.2"])
    rows += [
        ["ระยะทาบ ฝัง งอ และเหล็กเดือย",
         "คำนวณตาม ACI 318-19 ใน STR-CALC ข้อ 6.2 แล้ว รอวิศวกรยืนยันตำแหน่งทาบและรูปงอ" if laps_billed(civil_v2)
         else "ยังไม่มีในแบบ", "C4, REBAR-SCHEDULE"],
        ["ส่วนผสม การทดสอบ การบ่ม และอายุถอดแบบ", "ยังไม่มีในแบบ วิศวกรกำหนด", "STR-CALC, BOQ-CONC"],
        ["เลขฉบับมาตรฐานทั้งหมด", "ตามที่ตั้งไว้ในโปรแกรม ยังไม่ได้เทียบกับตัวเล่ม", "C3, STR-CALC, X2"],
    ]
    return rows


def standard_role(name: str, seismic_status: str) -> str:
    """What a cited standard did in this result. A reference without site data did not check anything."""
    if "1301" in name and seismic_status in {"EXEMPT_LOW_RISE_HOUSE", "CATEGORY_A_NOT_REQUIRED"}:
        return "ใช้ตรวจข้อยกเว้น บ้านหลังนี้ไม่ต้องคำนวณแรงแผ่นดินไหว รอวิศวกรยืนยัน"
    if "1301" in name:
        return ("ยังไม่ได้คำนวณ รอข้อมูลพื้นที่" if seismic_status in {"NEEDS_SITE_DATA", "PENDING", ""}
                else "ใช้ในโปรไฟล์การคำนวณรอบนี้ (Frozen Run Profile)")
    if "1311" in name:
        return "ใช้เป็นค่าอ้างอิงเบื้องต้น ยังไม่ใช่แรงลมของที่ตั้งจริง"
    return "ใช้ในโปรไฟล์การคำนวณรอบนี้ (Frozen Run Profile)"
