"""Cross-File Reconciliation Engine (REF24) and Structured Engineer Adjudication Register.

Implements:
1. REF24 cross-file comparisons on the active Run without blocking downloads:
   - REF01: A-24 standard lintel/post details vs per-opening lintel schedule (A-24 / A-11)
   - REF02: Ground datum & entry step levels across actual printed A6 and X3 PDFs (NOT CHECKED when unread)
   - REF17 / REF33: E4 branch conduit routes vs floor beams (beams_v2) and roof ring beams (RB-*)
   - REF20: Pile section type (I-22 square vs round) across C4, STR-CALC, and real BIM-MODEL IFC text (NOT CHECKED when IFC unread or pile size missing)
   - REF22: Wind & seismic storey drift across STR-CALC and X2 (never defaulting missing data to PASS)
   - REF28: Water supply stage diameters (SW-01..SW-04) across PUMP-CALC and PIPE-LAYOUT (SN)
   - REF34: Carport canopy edge beam uplift in A7 vs seat S8 connection in A7 / STR-CALC
2. Structured Engineer Adjudication Packets (HOLD / AWAITING_ENGINEER):
   - REF27 (L1/P1 section vs masonry wall thickness)
   - REF30-01 .. REF30-13 (all 13 individual review rows with Run evidence, discipline owner, and hold state)
   - REF31 (real exterior/semi-exterior receptacle count from Run positions, awaiting engineer IP rating specification)
   - REF34 (canopy uplift load case & seat S8)
   - REF39 (simultaneous appliance load on shared receptacle circuits)
   - REF44 (bare-frame vs infill-wall sway assumption & wind model)
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import math
import re
from typing import TYPE_CHECKING, Any

from app.services.calculators.civil_v2.pile_type import pile_type
from app.services.calculators.opening_detail import LINTEL_DEPTH, opening_details
from app.services.calculators.roof_beam_boxes import roof_beam_bodies
from app.services.calculators.roof_support_register import roof_supports
from app.services.calculators.roof_uplift_review import canopy_uplift_rows
from app.services.calculators.sway_review import WIND_DRIFT_REVIEW, lateral_verdict, lateral_verdict_text
from app.services.electrical_clearance_review import conduit_meets, meet_counts, water_axes
from app.services.electrical_route_review import routed_circuits

if TYPE_CHECKING:
    from app.services.generators.base import GeneratorInput

CROSS_FILE_HEADERS: list[str] = [
    "ข้อ (REF)",
    "ไฟล์/หน้า ต้นทาง A",
    "ค่า A (หน่วย)",
    "ไฟล์/หน้า เทียบ B",
    "ค่า B (หน่วย)",
    "ผลเทียบ / เหตุผล",
]

ADJUDICATION_HEADERS: list[str] = [
    "รหัส",
    "สาขาผู้รับผิดชอบ",
    "ค่าอ้างอิงจาก Run นี้",
    "ประเด็นตัดสินและข้อจำกัด",
    "เอกสารที่เกี่ยวข้อง · สถานะ",
]

_EXTERIOR_ROOM_TYPES = frozenset({"parking", "carport", "terrace", "porch", "balcony", "exterior", "veranda", "deck"})
_PDF_DATUM_RE = re.compile(
    r"(?:GROUND(?:\s+LEVEL)?|GL|ดินร่าง|ระดับดิน(?:เดิม|ถม|รอบบ้าน)?)\s*[:=]?\s*([+-]?\d+\.\d{2,3})",
    re.IGNORECASE,
)
# A STEP string may contain escaped quotes and semicolons, including the
# illustrative-length notice on the exported pile.
_IFC_PILE_RE = re.compile(
    r"#\d+\s*=\s*IFCPILE\((?:'[^']*'|[^';])*,\s*"
    r"\.(DRIVEN|BORED|JETGROUTING|COHESION|FRICTION|SUPPORT|USERDEFINED|NOTDEFINED)\.\s*,",
    re.IGNORECASE,
)
_IFC_RECT_RE = re.compile(r"IFCRECTANGLEPROFILEDEF\([^,]+,[^,]+,[^,]+,\s*([0-9.]+)\s*,\s*([0-9.]+)\s*\)", re.IGNORECASE)
_IFC_CIRCLE_RE = re.compile(r"IFCCIRCLEPROFILEDEF\([^,]+,[^,]+,[^,]+,\s*([0-9.]+)\s*\)", re.IGNORECASE)


OUTCOME_TEXT = {"PASS": "ตรงกัน", "FAIL": "ไม่ตรงหรือเกินเกณฑ์", "WARNING": "ค่าต่างกัน", "NOT_CHECKED": "ตรวจไม่ได้",
                "NOT_APPLICABLE": "ไม่เกี่ยวข้อง"}
REF30_HOUSE = {
    **{f"REF30-{i:02d}": "HIP" for i in (1, 2, 6, 7, 9, 10, 13)},
    **{f"REF30-{i:02d}": "MUJI" for i in (3, 4, 5)},
}
NEAR_LIMIT = 0.95  # Members at or above this share of a limit are listed for the engineer.


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _beam_uses(beam: Mapping[str, Any]) -> dict[str, float]:
    """The share of each beam limit that the frozen design uses."""
    uses = {"ดัด": beam.get("flexure_utilization"), "เฉือน": beam.get("shear_utilization"),
            "แรงด้านข้าง": (beam.get("lateral") or {}).get("utilization")}
    sag, limit = beam.get("deflection_mm"), beam.get("deflection_limit_mm")
    if sag is not None and limit:
        uses["แอ่น"] = float(sag) / float(limit)
    return {name: float(use) for name, use in uses.items() if use is not None and _is_number(use)}


def _share(values: Iterable[Any]) -> str:
    known = [float(value) for value in values if _is_number(value)]
    return f" ใช้ {100 * max(known):.1f}%" if known else " ไม่มีค่าการใช้กำลัง"


def _archetype_code(spec_json: Mapping[str, Any]) -> str:
    geom = spec_json.get("architecture_geometry") or {}
    pilot = (geom.get("pilot_layout") or ((spec_json.get("brief_configuration") or {}).get("pilot_layout")) or {})
    return str(pilot.get("archetype_id") or "")


_RUN_IN_SUBJECT = re.compile(r"\brun[- ]([0-9a-f-]{36})(?![\w-])", re.I)
_RUN_IN_IFC = re.compile(r"IFCPROPERTYSINGLEVALUE\('DesignRunId',\$,IFCTEXT\('([^']*)'\)", re.I)


def _pdf_pages(raw: bytes | str | None, run_id: str) -> list[str] | None:
    """Read only project PDFs that identify this Run in their export metadata."""
    if not isinstance(raw, bytes) or not raw.startswith(b"%PDF"):
        return None
    import pymupdf

    try:
        with pymupdf.open(stream=raw, filetype="pdf") as doc:
            subject = (doc.metadata or {}).get("subject") or ""
            if doc.needs_pass or set(_RUN_IN_SUBJECT.findall(subject.lower())) != {run_id}:
                return None
            return [" ".join(page.get_text().split()) for page in doc]
    except (pymupdf.FileDataError, RuntimeError, ValueError):
        return None


def _page_list(numbers: list[int]) -> str:
    """Page numbers of the file, with neighbours joined: 7-9, 12."""
    runs: list[list[int]] = []
    for number in numbers:
        if runs and number == runs[-1][1] + 1:
            runs[-1][1] = number
        else:
            runs.append([number, number])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in runs)


UNREAD = "ยังไม่ได้เปิดไฟล์"
NOT_PRINTED = "ไม่พบค่าในไฟล์"
Spot = tuple[str, tuple[str, ...]]  # A document code and the words that must stand together on one of its pages.


def _with_pages(check: dict[str, str], side: str, spots: Iterable[Spot], pages: Mapping[str, list[str] | None]) -> None:
    """Name the page of the issued file that prints the value. A pass needs the value in the file that was opened."""
    placed = []
    for code, words in spots:
        text = pages.get(code)
        if text is None:
            placed.append(f"{code} {UNREAD}")
            if check["outcome"] == "PASS":
                check["outcome"] = "NOT_CHECKED"
                check["reason"] = f"ไม่มี {code} ที่อ่านได้และยืนยันว่าเป็น Run นี้ · HOLD"
            continue
        found = [n for n, page in enumerate(text, 1)
                 if all(re.search(rf"(?<![\w.])(?<!\w-){re.escape(word)}(?![\w]|[.-]\w)", page) for word in words)]
        placed.append(f"{code} หน้า {_page_list(found)}" if found else f"{code} {NOT_PRINTED}")
        if not found and check["outcome"] == "PASS":
            check["outcome"] = "NOT_CHECKED"
            check["reason"] = f"เปิด {code} แล้วไม่พบค่าที่ใช้เทียบ จึงไม่สรุปว่าผ่าน"
    check[side] = f"{check[side]} · {' · '.join(placed)}"


def _extract_ground_levels_m(text: str | None) -> list[float]:
    if not text:
        return []
    found = {round(float(m.group(1)), 3) for m in _PDF_DATUM_RE.finditer(text)}
    return sorted(found)


def _count_exterior_receptacles(spec: Mapping[str, Any], elec: Mapping[str, Any]) -> tuple[int, list[str], bool]:
    """Count receptacles placed in exterior/semi-exterior rooms or on outer faces from real Run positions."""
    geom = spec.get("architecture_geometry") or {}
    room_types: dict[str, str] = {}
    room_names: dict[str, str] = {}
    for rm in geom.get("rooms") or ():
        if isinstance(rm, Mapping) and rm.get("id") is not None:
            rid = str(rm["id"])
            room_types[rid] = str(rm.get("room_type") or "").strip().lower()
            room_names[rid] = str(rm.get("name") or rm.get("room_code") or rid)

    devices = elec.get("coordination_devices")
    if not isinstance(devices, list) or not devices:
        return 0, [], False

    matched_labels: list[str] = []
    for dev in devices:
        if not isinstance(dev, Mapping):
            continue
        dtype = str(dev.get("device_type") or dev.get("type") or "").strip().lower()
        if dtype != "receptacle":
            continue
        rid = str(dev.get("room_id") or "")
        rtype = room_types.get(rid, "")
        rname = room_names.get(rid, rid)
        properties = dev.get("properties")
        props = properties if isinstance(properties, Mapping) else {}
        env = str(props.get("environment") or dev.get("environment") or "").strip().lower()
        is_exterior = (
            rtype in _EXTERIOR_ROOM_TYPES
            or any(tok in rtype for tok in ("park", "carport", "terrace", "porch", "balcon", "exterior"))
            or "exterior" in env
            or "outdoor" in env
            or (not rid)
        )
        if is_exterior:
            lbl = str(dev.get("label") or dev.get("id") or "RCPT")
            matched_labels.append(f"{lbl} ({rname})" if rname else lbl)
    return len(matched_labels), matched_labels, True


def _check_ref01(input_data: GeneratorInput) -> dict[str, str]:
    spec = input_data.spec_json or {}
    geom = spec.get("architecture_geometry") or {}
    if not geom.get("floors") or not geom.get("openings"):
        return {
            "ref": "REF01",
            "doc_a": "แบบมาตรฐาน",
            "val_a": "SC 100×100 / LT 100×150 mm",
            "doc_b": "ตารางรายช่องเปิด",
            "val_b": "ไม่มีรายการช่องเปิดในข้อมูลชุดนี้",
            "outcome": "NOT_CHECKED",
            "reason": "ไม่มีเรขาคณิตช่องเปิดสำหรับคำนวณทับหลังรายบาน ห้ามใช้เหล็กตัวอย่างแทนผลออกแบบ",
        }
    rows = opening_details(geom)
    designed = [r for r in rows if r.get("lintel") and (r["lintel"].get("design") or r["lintel"].get("post"))]
    missing: list[str] = []
    soffits: list[str] = []
    clashes: list[str] = []
    for row in rows:
        if row.get("type") not in {"door", "window"} or row.get("lintel"):
            continue
        number = str(row["number"])
        over = row.get("over") or {}
        clear = over.get("clear_mm")
        if not over.get("beam") or clear is None or not _is_number(clear) or clear >= LINTEL_DEPTH:
            missing.append(number)
        elif clear < 0:
            clashes.append(f"{number} ชน {over['beam']} {-clear:g} มม.")
        else:
            soffits.append(f"{number} ใช้ท้องคาน {over['beam']} อุด {clear:g} มม.")
    failed = [
        str(r["number"])
        for r in designed
        if (r["lintel"].get("design") and not r["lintel"]["design"].get("passed", True))
        or (r["lintel"].get("post") and not r["lintel"]["post"].get("passed", True))
    ]
    sizes = {str(d["code"]): str(d.get("section_mm") or "-") for r in designed
             if (d := r["lintel"].get("design") or {}).get("code")}
    val_b = f"{len(designed)} ช่อง ({', '.join(f'{k} {v}' for k, v in sorted(sizes.items())) or 'ตามตาราง'}) mm"
    printed = "อ้างรหัส L และ P รายช่อง ขนาดอยู่ในตาราง (mm)"
    if failed or clashes:
        problems = ([f"ทับหลัง/เสาเอ็นไม่ผ่านเกณฑ์ {', '.join(failed[:5])}"] if failed else []) + clashes[:4]
        return {
            "ref": "REF01",
            "doc_a": "รายละเอียดทั่วไป",
            "val_a": printed,
            "doc_b": "ตารางรายช่องเปิด",
            "val_b": f"ไม่ผ่าน {len(failed) + len(clashes)} ช่อง",
            "outcome": "FAIL",
            "reason": " · ".join([*problems, "HOLD"]),
        }
    if missing or soffits:
        notes = [f"ขาดผลคำนวณทับหลัง {', '.join(missing[:4])}"] if missing else []
        notes.extend(soffits[:4])
        return {
            "ref": "REF01",
            "doc_a": "รายละเอียดทั่วไป",
            "val_a": printed,
            "doc_b": "ตารางรายช่องเปิด",
            "val_b": f"ทวน {len(missing) + len(soffits)} ช่อง",
            "outcome": "WARNING",
            "reason": " · ".join([*notes, "รอวิศวกรยืนยัน ห้ามใช้เหล็กตัวอย่างแทน"]),
        }
    return {
        "ref": "REF01",
        "doc_a": "รายละเอียดทั่วไป",
        "val_a": printed,
        "doc_b": "ตารางรายช่องเปิด",
        "val_b": val_b,
        "outcome": "PASS",
        "reason": "แยกขอบเขตรูปมาตรฐานกับตารางทับหลังรายช่องตรงชุดข้อมูลเดียวกัน",
    }


def _check_ref02(
    input_data: GeneratorInput,
    rendered_artifacts: Mapping[str, bytes | str] | None = None,
) -> dict[str, str]:
    """Compare actual printed ground levels on A6 and X3. Never return PASS without reading both printed files."""
    artifacts = rendered_artifacts or {}
    levels, where = {}, {}
    for code in ("A6", "X3"):
        pages = _pdf_pages(artifacts.get(code), str(input_data.design_run_id))
        by_page = {n: found for n, page in enumerate(pages or (), 1) if (found := _extract_ground_levels_m(page))}
        levels[code] = sorted({z for found in by_page.values() for z in found})
        where[code] = f"{code} หน้า {_page_list(list(by_page))}" if by_page else f"{code} {UNREAD if pages is None else NOT_PRINTED}"
    a6_levels, x3_levels = levels["A6"], levels["X3"]
    if not a6_levels or not x3_levels:
        val_a = ", ".join(f"{z:+.3f} m" for z in a6_levels) if a6_levels else "ยังไม่ได้อ่านค่าจากไฟล์ A6"
        val_b = ", ".join(f"{z:+.3f} m" for z in x3_levels) if x3_levels else "ยังไม่ได้อ่านค่าจากไฟล์ X3"
        return {
            "ref": "REF02",
            "doc_a": f"รูปตัดอาคาร · {where['A6']}",
            "val_a": val_a,
            "doc_b": f"ผังบริเวณ · {where['X3']}",
            "val_b": val_b,
            "outcome": "NOT_CHECKED",
            "reason": "อ่านระดับดินจาก A6 และ X3 ของ Run นี้ได้ไม่ครบ ตรวจไฟล์และรหัส Run · HOLD",
        }
    agrees = set(a6_levels) == set(x3_levels)
    return {
        "ref": "REF02",
        "doc_a": f"รูปตัดอาคาร · {where['A6']}",
        "val_a": ", ".join(f"{z:+.3f} m" for z in a6_levels),
        "doc_b": f"ผังบริเวณ · {where['X3']}",
        "val_b": ", ".join(f"{z:+.3f} m" for z in x3_levels),
        "outcome": "PASS" if agrees else "FAIL",
        "reason": (
            "ระดับดินที่พิมพ์ใน A6 และ X3 ตรงกัน"
            if agrees
            else "ระดับดินที่พิมพ์ใน A6 ต่างจาก X3 · ต้องแยกระดับอ้างอิง ผิวสำเร็จ และระดับดินร่าง · HOLD"
        ),
    }


def _check_ref17_33(input_data: GeneratorInput) -> dict[str, str]:
    elec = (input_data.calc_results or {}).get("electrical") or {}
    geom = (input_data.spec_json or {}).get("architecture_geometry") or {}
    anc = geom.get("ancillary_geometry") or {}
    routes = routed_circuits(dict(elec)) if isinstance(elec, Mapping) else []
    rb_count = len(roof_beam_bodies(geom)) if routes else 0
    beam_count = len(anc.get("beams_v2") or ())
    if not routes or not rb_count or not beam_count or not all(c["branch_route"].get("segments") for c in routes):
        return {
            "ref": "REF17/33",
            "doc_a": "แนวท่อร้อยสายย่อย",
            "val_a": f"แนวท่อ 3 มิติ {len(routes)} วงจร",
            "doc_b": "คานพื้นและคาน RB",
            "val_b": f"คานพื้น {beam_count} / คานหลังคา {rb_count} ช่วง" if routes else "ยังไม่ได้ตรวจคาน",
            "outcome": "NOT_CHECKED",
            "reason": "ข้อมูลแนวท่อหรือรูปทรงคานไม่ครบสำหรับตรวจการตัดคานพื้นและคาน RB",
        }
    water = water_axes(input_data)
    meets = conduit_meets(dict(elec), dict(geom), water)
    counts = meet_counts(meets)
    fl_hits = counts["conduit_floor_beam_meets"]
    rb_hits = counts["conduit_roof_beam_meets"]
    total_hits = fl_hits + rb_hits
    return {
        "ref": "REF17/33",
        "doc_a": "CONDUIT MEETINGS",
        "val_a": f"ชนคานพื้น {fl_hits} จุด · ชนคาน RB {rb_hits} จุด",
        "doc_b": "คานพื้นและคาน RB",
        "val_b": f"ตรวจเทียบคานพื้น {beam_count} + คานหลังคา {rb_count} ช่วง",
        "outcome": "PASS" if total_hits == 0 else "FAIL",
        "reason": (
            "ท่อร้อยสายย่อยพ้นผิวคานพื้นและคานรัดหัวเสา RB ทุกช่วง"
            if total_hits == 0
            else f"พบท่อร้อยสายตัด/ชิดคานรวม {total_hits} จุด (คาน RB {rb_hits} จุด) ห้ามเจาะคานเอง · HOLD"
        ),
    }


def _check_ref20(
    input_data: GeneratorInput,
    rendered_artifacts: Mapping[str, bytes | str] | None = None,
) -> dict[str, str]:
    """Compare pile section type across C4/STR-CALC and actual BIM-MODEL IFC text without assuming defaults."""
    civil_v2 = ((input_data.calc_results or {}).get("civil") or {}).get("civil_v2") or {}
    geom = (input_data.spec_json or {}).get("architecture_geometry") or {}
    fnds = ((geom.get("ancillary_geometry") or {}).get("foundations_v2")) or civil_v2.get("foundations") or []
    if not fnds:
        return {
            "ref": "REF20",
            "doc_a": "ตารางฐานราก",
            "val_a": "ไม่มีข้อมูลฐานรากใน Run นี้",
            "doc_b": "BIM-MODEL (IfcPile)",
            "val_b": "ไม่ได้อ่านไฟล์ IFC",
            "outcome": "NOT_CHECKED",
            "reason": "ไม่มีรายการฐานรากในข้อมูลต้นทาง จึงไม่สรุปผล (NOT CHECKED)",
        }
    caps = [f for f in fnds if isinstance(f, Mapping) and f.get("foundation_type") == "pile_cap"]
    if not caps:
        return {
            "ref": "REF20",
            "doc_a": "C4 (ผังและตารางฐานราก)",
            "val_a": "ฐานแผ่ (ไม่มีฐานเข็ม)",
            "doc_b": "STR-CALC / BIM-MODEL",
            "val_b": "ไม่มีเข็มให้เทียบ",
            "outcome": "NOT_APPLICABLE",
            "reason": "โครงการนี้เป็นฐานแผ่ทั้งหมด ไม่มีเสาเข็ม",
        }

    # Never invent 220 mm or driven_square when source fields are missing.
    missing_size = [str(c.get("footing_code") or "?") for c in caps if c.get("pile_diameter_mm") is None or c.get("pile_count") is None]
    if missing_size:
        return {
            "ref": "REF20",
            "doc_a": "ตารางฐานราก",
            "val_a": f"ขาดขนาดหรือจำนวนเข็มที่ {', '.join(missing_size[:5])}",
            "doc_b": "BIM-MODEL (IfcPile)",
            "val_b": "เทียบไม่ได้",
            "outcome": "NOT_CHECKED",
            "reason": "ข้อมูลขนาดหรือจำนวนเสาเข็มในฐานรากไม่ครบ ห้ามเดาค่า 220 มม. หรือให้ผ่าน",
        }

    sizes = sorted({float(c["pile_diameter_mm"]) for c in caps})
    total_piles = sum(int(c["pile_count"]) for c in caps)
    types = ", ".join(pile_type(s) for s in sizes)
    raw_callouts = [str((c.get("rebar") or {}).get("callout") or "") for c in caps]
    raw_has_round_callout = any("Ø" in txt for txt in raw_callouts)

    raw_ifc = (rendered_artifacts or {}).get("BIM-MODEL")
    if raw_ifc is None:
        return {
            "ref": "REF20",
            "doc_a": "ตารางฐานราก",
            "val_a": f"พิมพ์ {types} · รวม {total_piles} ต้น" + (" (ต้นทางเดิมมีสัญลักษณ์ Ø)" if raw_has_round_callout else ""),
            "doc_b": "BIM-MODEL (IfcPile)",
            "val_b": "ยังไม่ได้เปิดอ่านไฟล์ IFC จริง",
            "outcome": "NOT_CHECKED",
            "reason": "ยังไม่ได้อ่านไฟล์ BIM-MODEL.ifc จริง จึงไม่ให้ PASS ข้ามไฟล์ (NOT CHECKED)",
        }

    ifc_text = raw_ifc.decode("utf-8", errors="replace") if isinstance(raw_ifc, bytes) else str(raw_ifc)
    if {key.lower() for key in _RUN_IN_IFC.findall(ifc_text)} != {str(input_data.design_run_id)}:
        return {
            "ref": "REF20",
            "doc_a": "ตารางฐานราก",
            "val_a": f"{types} · {total_piles} ต้น",
            "doc_b": "BIM-MODEL (IfcPile)",
            "val_b": "ตรวจรหัส Run ไม่ผ่าน",
            "outcome": "NOT_CHECKED",
            "reason": "ไม่มี DesignRunId หรือรหัสไม่ตรงกับ Run นี้ · HOLD",
        }
    ifc_enums = [m.group(1).upper() for m in _IFC_PILE_RE.finditer(ifc_text)]
    if not ifc_enums:
        return {
            "ref": "REF20",
            "doc_a": "ตารางฐานราก",
            "val_a": f"{types} · {total_piles} ต้น",
            "doc_b": "BIM-MODEL (IfcPile)",
            "val_b": "ไม่พบเอนทิตี IFCPILE ในไฟล์",
            "outcome": "FAIL",
            "reason": "ไม่พบ IFCPILE ในไฟล์ BIM-MODEL.ifc ทั้งที่ฐานรากเป็น pile_cap · HOLD",
        }
    ifc_count = len(ifc_enums)
    distinct_enums = sorted(set(ifc_enums))
    has_circle_pile = "BORED" in distinct_enums or (
        bool(_IFC_CIRCLE_RE.search(ifc_text)) and "DRIVEN" not in distinct_enums
    )
    rect_sizes_mm = sorted({
        round(1000.0 * float(m.group(1)), 1)
        for m in _IFC_RECT_RE.finditer(ifc_text)
        if abs(float(m.group(1)) - float(m.group(2))) < 1e-6
        and any(abs(1000.0 * float(m.group(1)) - s) < 0.5 for s in sizes)
    })
    count_mismatch = ifc_count != total_piles
    shape_conflict = (has_circle_pile and "I-22" in types) or ("I-22" in types and not rect_sizes_mm)
    first = _IFC_PILE_RE.search(ifc_text)
    ifc_desc = f"{'/'.join(distinct_enums)} {ifc_count} ต้น"
    ifc_where = f"BIM-MODEL (IfcPile เริ่มที่ {first.group(0).split('=')[0].strip() if first else '-'}) ไม่มีเลขหน้า"
    if count_mismatch or shape_conflict:
        return {
            "ref": "REF20",
            "doc_a": "ตารางฐานราก",
            "val_a": f"{types} · {total_piles} ต้น",
            "doc_b": ifc_where,
            "val_b": ifc_desc,
            "outcome": "FAIL",
            "reason": "ชนิดหรือจำนวนเข็มใน BIM-MODEL.ifc ขัดกับตารางโครงสร้าง · HOLD",
        }
    return {
        "ref": "REF20",
        "doc_a": "ตารางฐานราก",
        "val_a": f"{types} · {total_piles} ต้น",
        "doc_b": ifc_where,
        "val_b": ifc_desc,
        # A square profile anywhere in the file cannot verify the physical
        # section of any particular pile, even if the size and count agree.
        "outcome": "NOT_CHECKED",
        "reason": "จำนวนเข็มตรงกัน กรอบนอกใน IFC ไม่ยืนยันหน้าตัดจริง รอวิศวกรยืนยันชนิด หน้าตัด ความยาวและกำลังเข็ม · HOLD",
    }


def _check_ref22(input_data: GeneratorInput) -> dict[str, str]:
    civil_v2 = ((input_data.calc_results or {}).get("civil") or {}).get("civil_v2") or {}
    lateral = civil_v2.get("lateral_analysis")
    if not isinstance(lateral, Mapping) or not lateral:
        return {
            "ref": "REF22",
            "doc_a": "STR-CALC (Storey shear & drift)",
            "val_a": "ไม่มีตารางแรงด้านข้าง",
            "doc_b": "X2 ข้อ 3 (ไฟล์นี้)",
            "val_b": "NOT CHECKED",
            "outcome": "NOT_CHECKED",
            "reason": "Run นี้ยังไม่มีผลวิเคราะห์การเซด้านข้าง ห้ามตั้งต้นว่าผ่าน",
        }
    verdict = lateral_verdict(lateral)
    storeys = lateral.get("storeys") or []
    ratios = [int(r["wind_drift_ratio"]) for r in storeys if r.get("wind_drift_ratio") is not None]
    min_ratio = f"h/{min(ratios)}" if ratios else "ไม่มีค่า"
    outcome = {True: "PASS", False: "FAIL", None: "NOT_CHECKED"}[verdict["passed"]]
    summary = [f"{label} {len(verdict[key])}" for key, label in (
        ("failed", "ไม่ผ่าน"), ("review", "เกินเกณฑ์ทวน"), ("unchecked", "ยังไม่ได้ตรวจ")
    ) if verdict[key]]
    return {
        "ref": "REF22",
        "doc_a": "การเซรายชั้น",
        "val_a": f"ลมต่ำสุด {min_ratio} (เกณฑ์ทวน h/{WIND_DRIFT_REVIEW})",
        "doc_b": "X2 ข้อ 3 (ไฟล์นี้)",
        "val_b": " · ".join(summary) or lateral_verdict_text(lateral),
        "outcome": outcome,
        "reason": lateral_verdict_text(lateral),
    }


def _check_ref28(input_data: GeneratorInput) -> dict[str, str]:
    san = (input_data.calc_results or {}).get("sanitary") or {}
    rm = san.get("route_measurements") if isinstance(san, Mapping) else None
    sw = (rm.get("site_works") if isinstance(rm, Mapping) else None) or {}
    pipes = [p for p in (sw.get("pipes") or ()) if isinstance(p, Mapping) and p.get("system") == "supply"]
    if not pipes:
        return {
            "ref": "REF28",
            "doc_a": "ข้อ 5",
            "val_a": f"เมนสเปก {(san.get('route_constraints') or {}).get('main_supply_diameter_mm', '-')} mm",
            "doc_b": "แผ่น SN นอกอาคาร",
            "val_b": "ไม่มีทะเบียน SW-01..SW-04 ใน Run นี้",
            "outcome": "NOT_CHECKED",
            "reason": "ไม่มีทะเบียนท่อประปานอกอาคาร SW-01..SW-04 ให้เทียบรายช่วง",
        }
    from app.services.generators.pump_calculation_model import build_pump_calculation_model

    try:
        pump_model = build_pump_calculation_model(input_data)
        pump_payload = pump_model.to_payload() if hasattr(pump_model, "to_payload") else {}
    except Exception:
        pump_payload = {}
    site_supply = pump_payload.get("site_supply_mm") or {}
    sn_by_id = {str(p["id"]): int(round(float(p["diameter_mm"]))) for p in pipes if p.get("id") and p.get("diameter_mm")}
    expected_chain = {
        "SW-01": ("CW-01", "WM-01"),
        "SW-02": ("WM-01", "WT-01"),
        "SW-03": ("WT-01", "PU-01"),
        "SW-04": ("PU-01", "IN-01"),
    }
    mismatches: list[str] = []
    for stage_id, (exp_from, exp_to) in expected_chain.items():
        pipe_row = next((p for p in pipes if str(p.get("id")) == stage_id), None)
        if pipe_row is None:
            mismatches.append(f"ขาด {stage_id}")
            continue
        if (str(pipe_row.get("from")), str(pipe_row.get("to"))) != (exp_from, exp_to):
            mismatches.append(f"{stage_id} จุดต่อ {pipe_row.get('from')}→{pipe_row.get('to')}")
        if site_supply and stage_id in site_supply and int(site_supply[stage_id]) != sn_by_id.get(stage_id):
            mismatches.append(f"{stage_id}: PUMP={site_supply[stage_id]} vs SN={sn_by_id.get(stage_id)} mm")
    main_mm = (san.get("route_constraints") or {}).get("main_supply_diameter_mm")
    if main_mm is not None:
        for pre_tank in ("SW-01", "SW-02"):
            if pre_tank in sn_by_id and int(round(float(main_mm))) != sn_by_id[pre_tank]:
                mismatches.append(f"{pre_tank}={sn_by_id[pre_tank]} mm ขัดกับสเปกเมน {int(round(float(main_mm)))} mm")
    sn_summary = ", ".join(f"{k}={v}" for k, v in sorted(sn_by_id.items()) if k in expected_chain)
    pump_summary = (
        ", ".join(f"{k}={v}" for k, v in sorted(site_supply.items()) if k in expected_chain)
        if site_supply
        else f"เมน {main_mm or '-'} mm (รุ่นก่อนแยก site_supply_mm)"
    )
    return {
        "ref": "REF28",
        "doc_a": "ข้อ 5",
        "val_a": f"{pump_summary} mm",
        "doc_b": "SITE WATER SN",
        "val_b": f"{sn_summary} mm",
        "outcome": "FAIL" if mismatches else ("PASS" if site_supply else "NOT_CHECKED"),
        "reason": (
            "พบความขัดกันของขนาดท่อช่วงเดียวกัน: " + "; ".join(mismatches) + " · HOLD"
            if mismatches
            else (
                "เทียบขนาดท่อตามรหัสช่วงเดียวกัน (ก่อนถัง SW-01/02 และหลังปั๊ม SW-03/04) ตรงกัน"
                if site_supply
                else "Run รุ่นก่อนแยกทะเบียน site_supply_mm ใน PUMP-CALC จึงยังไม่สรุป PASS รายช่วง"
            )
        ),
    }


def _check_ref34(input_data: GeneratorInput) -> dict[str, str]:
    geom = (input_data.spec_json or {}).get("architecture_geometry") or {}
    anc = geom.get("ancillary_geometry") or {}
    rows = canopy_uplift_rows(anc)
    if not rows:
        return {
            "ref": "REF34",
            "doc_a": "A7 (ตารางแรงยกคานริมโรงรถ)",
            "val_a": "ไม่มีคานริมโรงรถ (canopy_edge_beam)",
            "doc_b": "A7 / STR-CALC (จุดต่อ S8)",
            "val_b": "ไม่เกี่ยวข้องกับแบบนี้",
            "outcome": "NOT_APPLICABLE",
            "reason": "แบบนี้ไม่มีคานเหล็กริมหลังคาโรงรถแยกช่วง",
        }
    r = rows[0]
    seat_txt = f"{r['seat_pull_kn']:.3f} kN" if r["seat_pull_kn"] is not None else "ไม่มีค่า"
    return {
        "ref": "REF34",
        "doc_a": f"{r['plane_label']} Normal Reactions",
        "val_a": f"{r['beam_pull_kn']:.3f} kN ต่อปลาย ({r['case']})",
        "doc_b": f"จุดต่อ {r['seat_code']}",
        "val_b": seat_txt,
        "outcome": "PASS" if r["agrees"] is True else ("NOT_CHECKED" if r["agrees"] is None else "WARNING"),
        "reason": (
            "แรงยกคานริมโรงรถกับจุดต่อตรงกัน"
            if r["agrees"] is True
            else f"แสดงทั้งสองค่า ({r['beam_pull_kn']:.3f} kN และ {seat_txt}) ระบบไม่เลือกค่าเอง · รอวิศวกรชี้ขาดกรณีแรงและจุดต่อ (HOLD)"
        ),
    }


# The issued files that the comparison opens. X2 is made after them.
COMPARED_DOCUMENTS = ("A6", "X3", "BIM-MODEL", "A-24", "E4", "C4", "A7", "STR-CALC", "PUMP-CALC", "PIPE-LAYOUT")


def _printed_places(input_data: GeneratorInput) -> dict[str, dict[str, list[Spot]]]:
    """Where each compared value is printed: the document and the words beside it."""
    calc, geom = input_data.calc_results or {}, (input_data.spec_json or {}).get("architecture_geometry") or {}
    anc = geom.get("ancillary_geometry") or {}
    civil_v2 = (calc.get("civil") or {}).get("civil_v2") or {}
    places: dict[str, dict[str, list[Spot]]] = {
        "REF01": {"doc_a": [("A-24", ("STIFFENER & LINTEL DETAILS",))], "doc_b": [("A-24", ("LINTELS BY OPENING",))]},
        "REF28": {"doc_a": [("PUMP-CALC", ("SW-01", "SW-04"))], "doc_b": [("PIPE-LAYOUT", ("SW-01", "SW-04"))]},
    }
    beam = next((str(b["beam_code"]) for b in anc.get("beams_v2") or () if b.get("beam_code")), None)
    ring = next((str(r["code"]) for r in (anc.get("roof_structure_v2") or {}).get("ring_beams") or () if r.get("code")), None)
    places["REF17/33"] = {"doc_a": [("E4", ("CONDUIT MEETINGS",))],
                          "doc_b": [(doc, (code,)) for doc, code in (("C4", beam), ("A7", ring)) if code]}
    cap = next((f for f in anc.get("foundations_v2") or civil_v2.get("foundations") or ()
                if f.get("foundation_type") == "pile_cap" and f.get("footing_code")), None)
    if cap:
        shape = re.findall(r"I-\d+", pile_type(float(cap["pile_diameter_mm"]))) if cap.get("pile_diameter_mm") else []
        places["REF20"] = {"doc_a": [(doc, (str(cap["footing_code"]), *shape)) for doc in ("C4", "STR-CALC")]}
    ratios = [int(r["wind_drift_ratio"]) for r in (civil_v2.get("lateral_analysis") or {}).get("storeys") or ()
              if r.get("wind_drift_ratio") is not None]
    if ratios:
        places["REF22"] = {"doc_a": [("STR-CALC", (f"h/{min(ratios)}",))]}
    if rows := canopy_uplift_rows(anc):
        places["REF34"] = {"doc_a": [("A7", (f"{rows[0]['beam_pull_kn']:.3f}",))]}
        if rows[0]["seat_pull_kn"] is not None:
            places["REF34"]["doc_b"] = [("STR-CALC", (f"{rows[0]['seat_pull_kn']:.3f}",))]
    return places


def build_cross_file_reconciliation(
    input_data: GeneratorInput,
    rendered_artifacts: Mapping[str, bytes | str] | None = None,
) -> list[dict[str, str]]:
    """Run REF24 cross-file comparisons on the active Run and on the files that it issued."""
    checks = _compare(input_data, rendered_artifacts)
    places = _printed_places(input_data)
    pages = {code: _pdf_pages((rendered_artifacts or {}).get(code), str(input_data.design_run_id))
             for code in COMPARED_DOCUMENTS if code not in {"BIM-MODEL", "A6", "X3"}}
    for check in checks:
        if check["outcome"] != "NOT_APPLICABLE":
            for side, spots in places.get(check["ref"], {}).items():
                _with_pages(check, side, spots, pages)
    return checks


def _compare(
    input_data: GeneratorInput, rendered_artifacts: Mapping[str, bytes | str] | None,
) -> list[dict[str, str]]:
    return [
        _check_ref01(input_data),
        _check_ref02(input_data, rendered_artifacts),
        _check_ref17_33(input_data),
        _check_ref20(input_data, rendered_artifacts),
        _check_ref22(input_data),
        _check_ref28(input_data),
        _check_ref34(input_data),
    ]


def cross_file_table_rows(checks: list[dict[str, str]]) -> list[list[str]]:
    def label(c: dict[str, str]) -> str:
        if c["ref"] == "REF01" and c["outcome"] == "WARNING":
            return "ต้องทวน"
        return OUTCOME_TEXT[c["outcome"]]

    return [
        [c["ref"], c["doc_a"], c["val_a"], c["doc_b"], c["val_b"], f"{label(c)}: {c['reason']}"]
        for c in checks
    ]


def build_engineer_adjudication_packets(input_data: GeneratorInput) -> list[dict[str, str]]:
    """Build structured HOLD packets for REF27, REF30 (all 13 rows individually), REF31, REF34, REF39, and REF44."""
    spec = input_data.spec_json or {}
    calc = input_data.calc_results or {}
    geom = spec.get("architecture_geometry") or {}
    anc = geom.get("ancillary_geometry") or {}
    arch = _archetype_code(spec)
    civil_v2 = ((calc.get("civil") or {}).get("civil_v2")) or {}
    elec = calc.get("electrical") or {}
    earthing = calc.get("earthing") or {}
    roof_v2 = anc.get("roof_structure_v2") or {}

    col_by_base: dict[str, list[Mapping[str, Any]]] = {}
    for c in civil_v2.get("column_designs") or ():
        if isinstance(c, Mapping):
            base = str(c.get("column_label") or "").split("-F")[0]
            col_by_base.setdefault(base, []).append(c)

    beam_by_code = {
        str(b.get("beam_code") or b.get("beam_id")): b
        for b in (civil_v2.get("beam_designs") or ())
        if isinstance(b, Mapping)
    }
    for b_geom in anc.get("beams_v2") or ():
        if isinstance(b_geom, Mapping) and str(b_geom.get("id")) in beam_by_code:
            beam_by_code[str(b_geom.get("beam_code"))] = beam_by_code[str(b_geom["id"])]

    rb_by_code = {
        str(r.get("code")): r
        for r in (roof_v2.get("ring_beams") or ())
        if isinstance(r, Mapping)
    }

    def other(house_tag: str) -> str | None:
        """These members were named on one reference house. Another house has its own codes."""
        return f"ข้อนี้อ้างอิงแบบ {house_tag} ไม่ใช้กับแบบ {arch}" if arch and house_tag.split()[0] not in arch else None

    def fmt_cols(targets: tuple[str, ...], house_tag: str) -> str:
        if skip := other(house_tag):
            return skip
        found = []
        for t in targets:
            segs = col_by_base.get(t) or ()
            if segs:
                s0 = segs[0]
                blk = " (ติดเขตที่จอดรถ/ช่องเปิด)" if any(s.get("blocked_by_plan") for s in segs) else ""
                found.append(
                    f"{t}: {s0.get('width_mm', '-')}×{s0.get('depth_mm', '-')} mm "
                    f"{s0.get('bar_count', '-')}-DB{s0.get('bar_diameter_mm', '-')}{_share([s.get('utilization') for s in segs])}{blk}"
                )
            else:
                found.append(f"{t} ไม่พบใน Run นี้")
        return " · ".join(found) if found else f"รอผล Run ของแบบ {house_tag} (Run นี้ไม่พบเสารหัส {', '.join(targets)})"

    def fmt_beams(targets: tuple[str, ...], house_tag: str) -> str:
        if skip := other(house_tag):
            return skip
        found = []
        for t in targets:
            if t in beam_by_code:
                b = beam_by_code[t]
                if not all(_is_number(b.get(key)) for key in ("width_m", "depth_m", "top_bar_count",
                                                                  "bottom_bar_count", "main_bar_diameter_mm")):
                    found.append(f"{t} ขาดข้อมูลหน้าตัดหรือเหล็กเสริม")
                    continue
                w = round(1000 * float(b["width_m"]))
                d = round(1000 * float(b["depth_m"]))
                found.append(f"{t}: {w}×{d} mm บน {b.get('top_bar_count')}/ล่าง {b.get('bottom_bar_count')}-DB{b.get('main_bar_diameter_mm')}{_share(_beam_uses(b).values())}")
            elif t in rb_by_code:
                d_rb = rb_by_code[t].get("design") or {}
                if not all(d_rb.get(k) for k in ("width_mm", "depth_mm", "callout")):
                    found.append(f"{t} ขาดข้อมูลหน้าตัดหรือเหล็กเสริม")
                    continue
                found.append(f"{t}: {d_rb.get('width_mm')}×{d_rb.get('depth_mm')} mm ({d_rb.get('callout')}){_share([d_rb.get('ratio')])}")
            else:
                found.append(f"{t} ไม่พบใน Run นี้")
        return " · ".join(found) if found else f"รอผล Run ของแบบ {house_tag} (Run นี้ไม่พบคาน {', '.join(targets)})"

    def fmt_bars(targets: tuple[str, ...], house_tag: str) -> str:
        if skip := other(house_tag):
            return skip
        found = []
        for t in targets:
            if segs := sorted(col_by_base.get(t) or (), key=lambda s: int(s.get("floor_number") or 0)):
                found.append(f"{t}: " + " / ".join(
                    f"ชั้น {s.get('floor_number')} {s.get('bar_count')}-DB{s.get('bar_diameter_mm')}" for s in segs))
            else:
                found.append(f"{t} ไม่พบใน Run นี้")
        return " · ".join(found) if found else f"Run นี้ไม่พบเสารหัส {', '.join(targets)}"

    near = [(use, f"{code} {name}") for code, b in beam_by_code.items() if code == str(b.get("beam_code"))
            for name, use in _beam_uses(b).items()]
    near += [(float(c["utilization"]), f"{c.get('column_label')} แรงอัดร่วมดัด") for c in civil_v2.get("column_designs") or ()
             if isinstance(c, Mapping) and _is_number(c.get("utilization"))]
    near += [(float(r["design"]["ratio"]), f"{code} คาน RB") for code, r in rb_by_code.items()
             if _is_number((r.get("design") or {}).get("ratio"))]
    near = sorted((row for row in near if row[0] >= NEAR_LIMIT), key=lambda row: (-row[0], row[1]))
    near_txt = ", ".join(f"{name} {100 * use:.1f}%" for use, name in near[:12]) + (
        f" และอีก {len(near) - 12} รายการ" if len(near) > 12 else "")

    openings = opening_details(geom) if geom.get("floors") and geom.get("openings") else []
    # As in lintel_members, the first dimension of a post runs along the wall.
    sections: dict[str, set[tuple[float, float]]] = {"P1": set(), "L1": set()}
    for row in openings:
        lintel = row.get("lintel") or {}
        for kind, code, axis in (("post", "P1", 1), ("design", "L1", 0)):
            part = lintel.get(kind) or {}
            dims = part.get("section_mm") or []
            wall = row.get("wall_mm")
            if (part.get("code") == code and len(dims) == 2 and _is_number(dims[axis])
                    and wall is not None and _is_number(wall)):
                sections[code].add((float(dims[axis]), float(wall)))
    section_notes = []
    for code, sizes in sections.items():
        if not sizes:
            section_notes.append(f"{code} ไม่มีมิติรายช่อง")
        for depth, wall_mm in sorted(sizes):
            section_notes.append(f"{code} {depth:g} / ผนัง {wall_mm:g} มม. ต่าง {wall_mm - depth:+g} มม.")
    lintel_l5 = [
        f"{r['number']}: {((r.get('lintel') or {}).get('design') or {}).get('section_mm')} {((r.get('lintel') or {}).get('design') or {}).get('bars')}"
        for r in openings
        if ((r.get("lintel") or {}).get("design") or {}).get("code") == "L5"
    ]

    # Electrical & earthing facts
    main_brk = elec.get("main_breaker_a")
    demand_w = elec.get("total_demand_w")
    svc_type = elec.get("service_type") or (spec.get("electrical") or {}).get("service_type") or "รอระบุ"
    feeder_txt = str(elec.get("main_feeder_cable") or elec.get("feeder_spec") or "ยังไม่ระบุขนาดสายเมน")
    conductor = (earthing.get("conductor") or {}) if isinstance(earthing, Mapping) else {}
    csa = conductor.get("min_csa_mm2")
    earth_wire = f"สายดินคำนวณขั้นต่ำ {csa:g} ตร.มม." if _is_number(csa) else "ยังไม่ระบุขนาดสายดิน"
    earth_sys = (earthing.get("system_check") or {}) if isinstance(earthing, Mapping) else {}
    earth_txt = (
        f"{earth_sys.get('system_type') or 'ยังไม่ระบุระบบ'} · R={earth_sys.get('resistance_ohm', '-')} ohm"
        if earth_sys
        else "รอวัดค่าความต้านทานดินหน้างาน"
    )

    # Roof RB headroom & short rafters
    rb_clear = []
    for code in ("RB-03", "RB-10"):
        if code in rb_by_code:
            rb = rb_by_code[code]
            hr = rb.get("headroom") or {}
            clear_txt = "ยังไม่ระบุระดับท้องคาน"
            if _is_number(hr.get("clear_m")):
                clear_txt = f"สุทธิ {hr['clear_m']:.2f} m"
            elif _is_number(rb.get("bottom_mm")):
                clear_txt = f"ท้องคาน {rb['bottom_mm']/1000:+.3f} m"
            rb_clear.append(f"{code} ({clear_txt})")
        elif rb_clear or rb_by_code:
            rb_clear.append(f"{code} ไม่พบใน Run นี้")
    try:
        supports_reg = roof_supports(spec) if geom.get("floors") else None
    except ValueError:
        supports_reg = None  # A7 names the conflicting roof data. This list must still be issued.
    short_rafters = [
        f"{p['label']}: {sum(o['code'] == 'no_tie_beam' for o in p['open'])} จันทันสั้น"
        for p in ((supports_reg or {}).get("planes") or ())
        if any(o["code"] == "no_tie_beam" for o in p["open"])
    ]

    profile = civil_v2.get("profile") or {}
    soil = profile.get("soil") or {}
    seismic = profile.get("seismic") or {}
    soil_seismic_txt = (
        f"ดิน {soil.get('allowable_bearing_kpa', '-')} kPa ({soil.get('source_status', 'assumed')}) · "
        f"แผ่นดินไหว {seismic.get('province') or 'ไม่ระบุจังหวัด'} ({seismic.get('status', 'NEEDS_SITE_DATA')})"
    )

    # Socket circuits simultaneous load check (REF39) & real exterior receptacle count (REF31 / A1 fix)
    circuits = elec.get("circuits") or []
    socket_ckts = [
        c for c in circuits
        if isinstance(c, Mapping) and str(c.get("load_type") or c.get("type") or "").lower() in {"receptacle", "socket", "general_power"}
    ]
    # Connected VA is not a demand in W. Report the smallest arithmetic margin, never a usable spare load.
    voltage = elec.get("voltage_ln")
    loaded = [float(c["connected_load_va"]) for c in socket_ckts if _is_number(c.get("connected_load_va"))]
    socket_text = f"เต้ารับ {len(socket_ckts)} วงจร"
    if loaded:
        socket_text += f" · โหลดต่อวงจรสูงสุด {max(loaded):g} VA"
    margins = []
    for c in socket_ckts:
        if (voltage is None or not _is_number(voltage) or voltage <= 0 or c.get("poles") != 1
                or not _is_number(c.get("connected_load_va")) or not _is_number(c.get("breaker_a"))):
            continue
        margins.append((voltage * c["breaker_a"] - c["connected_load_va"], str(c.get("circuit_id") or "-")))
    if margins and len(margins) == len(socket_ckts):
        diff, code = min(margins)
        socket_text += f" · {code} พิกัดลบโหลดต่ำสุด {diff:g} VA ห้ามใช้อนุมัติเพิ่มโหลด"
    else:
        socket_text += " · ข้อมูลเทียบพิกัดรายวงจรไม่ครบ"
    ext_count, ext_labels, has_coord_devices = _count_exterior_receptacles(spec, elec if isinstance(elec, Mapping) else {})
    if not has_coord_devices:
        ext_ref_txt = "ยังไม่มีพิกัดเต้ารับใน Run นี้ · รอวิศวกรระบุชนิดกันน้ำสำหรับเต้ารับภายนอก"
    elif ext_count == 0:
        ext_ref_txt = "ไม่พบเต้ารับในพื้นที่ภายนอก/กึ่งภายนอกใน Run นี้ · รอวิศวกรระบุชนิดกันน้ำหากเพิ่มจุดภายนอก"
    else:
        sample_lbls = ", ".join(ext_labels[:4]) + (f" (+{ext_count - 4})" if ext_count > 4 else "")
        ext_ref_txt = f"เต้ารับพื้นที่ภายนอก/กึ่งภายนอก {ext_count} จุด ({sample_lbls}) · รอวิศวกรระบุชนิดกันน้ำ"

    canopy_rows = canopy_uplift_rows(anc)
    canopy_txt = (
        f"{canopy_rows[0]['plane_label']} คาน {canopy_rows[0]['beam_pull_kn']:.3f} kN vs จุดต่อ {canopy_rows[0]['seat_code']} "
        f"{canopy_rows[0]['seat_pull_kn'] if canopy_rows[0]['seat_pull_kn'] is not None else '-'} kN"
        if canopy_rows
        else "ไม่มีคานริมโรงรถใน Run นี้"
    )

    lateral = civil_v2.get("lateral_analysis") or {}
    wind_p = ((lateral.get("wind") or {}).get("pressure_kpa"))
    drifts = [f"ชั้น {s.get('storey', '?')} แกน {s.get('axis', '?')} h/{s['wind_drift_ratio']:g}"
              for s in lateral.get("storeys") or () if _is_number(s.get("wind_drift_ratio"))]
    drift_txt = ", ".join(drifts) if drifts else "ไม่มีผลการเซ"

    packets: list[dict[str, str]] = [
        {
            "id": "REF27",
            "owner": "วิศวกรโครงสร้าง / สถาปนิก",
            "reference": "ขนาดขวางผนัง · " + " · ".join(section_notes),
            "scope": "ทวนผลต่างความหนาผนังลบขนาดขวาง P1/L1 กับวิธีฉาบจับเซี้ยม ผลต่างไม่ใช่ความหนาปูนฉาบ ห้ามเปลี่ยนหน้าตัดก่อนวิศวกรยืนยัน",
            "sheets_status": "A-24, A-11 · Engineering HOLD",
        },
        {
            "id": "REF30-01",
            "owner": "วิศวกรโครงสร้าง",
            "reference": fmt_cols(("C-B1", "C-C2", "C-B2"), "HIP"),
            "scope": "ทวนกำลังเสากลุ่มรับที่จอดรถและโถงของ HIP เทียบข้อจำกัดความหนาผนังและช่องเปิด",
            "sheets_status": "C4 (S-14/S-15), STR-CALC · Engineering HOLD",
        },
        {
            "id": "REF30-02",
            "owner": "วิศวกรโครงสร้าง",
            "reference": fmt_beams(("GB-01", "RB-03", "RB-07"), "HIP"),
            "scope": "ทวนคานคอดิน GB-01 และคานรัดหัวเสา RB-03, RB-07 ของ HIP ทั้งโมเมนต์ แรงเฉือน และการแอ่น",
            "sheets_status": "C4 (S-09/S-18), A7, STR-CALC · Engineering HOLD",
        },
        {
            "id": "REF30-03",
            "owner": "วิศวกรโครงสร้าง",
            "reference": fmt_beams(("GB-04", "GB-12", "RB-13"), "MUJI"),
            "scope": "ทวนคานคอดิน GB-04, GB-12 และคานรัดหัวเสา RB-13 ของ MUJI รายช่วง",
            "sheets_status": "C4 (S-09/S-18), A7, STR-CALC · Engineering HOLD",
        },
        {
            "id": "REF30-04",
            "owner": "วิศวกรโครงสร้าง",
            "reference": " · ".join(lintel_l5) if lintel_l5 else other("MUJI") or "Run นี้ไม่มีทับหลังรหัส L5",
            "scope": "ทวนทับหลังช่วงกว้างโรงรถ MUJI รหัส L5 ระยะนั่งบ่าและเหล็กเสริมรับน้ำหนักผนังเหนือช่อง",
            "sheets_status": "A-24, A-11, STR-CALC · Engineering HOLD",
        },
        {
            "id": "REF30-05",
            "owner": "วิศวกรโครงสร้าง",
            "reference": fmt_cols(("C-A1", "C-A2"), "MUJI"),
            "scope": "ทวนเสามุมและเสาริมโรงรถ MUJI กลุ่ม C-A1, C-A2 ภายใต้แรงลมและแรงยกหลังคา",
            "sheets_status": "C4 (S-14/S-15), STR-CALC · Engineering HOLD",
        },
        {
            "id": "REF30-06",
            "owner": "วิศวกรโครงสร้าง",
            "reference": fmt_bars(("C-A1", "C-C3"), "HIP"),
            "scope": "ทวนความต่อเนื่องขนาดและจำนวนเหล็กยืนเสาชั้นล่างกับชั้นบนที่กริด A-1 และ C-3 และตำแหน่งทาบในแผ่น S-14",
            "sheets_status": "C4 (S-14/S-15), REBAR-SCHEDULE · Engineering HOLD",
        },
        {
            "id": "REF30-07",
            "owner": "วิศวกรไฟฟ้า",
            "reference": f"เมน {main_brk or '-'} A · Demand {demand_w or '-'} W ({svc_type}) · แบบ {arch or 'Run นี้'}",
            "scope": "ทวนพิกัดเมนเบรกเกอร์ มิเตอร์การไฟฟ้า และพิกัดตัดกระแสลัดวงจร (Ic) ของบ้าน HIP",
            "sheets_status": "SLD, LOAD-SCHEDULE, BOQ-ELEC · Engineering HOLD",
        },
        {
            "id": "REF30-08",
            "owner": "วิศวกรไฟฟ้า",
            "reference": f"{feeder_txt} · {earth_wire} · {earth_txt}",
            "scope": "ทวนขนาดสายประธาน สายต่อหลักดิน และชนิดท่อร้อยสายเมนตามมาตรฐาน วสท. 2001-56 ทั้งสองแบบ",
            "sheets_status": "SLD, LOAD-SCHEDULE, E4 · Engineering HOLD",
        },
        {
            "id": "REF30-09",
            "owner": "สถาปนิก / วิศวกรโครงสร้าง",
            "reference": " · ".join(rb_clear) if rb_clear else "รอตรวจใน Run HIP ที่มีคาน RB-03 และ RB-10",
            "scope": "ทวนระยะลอดสุทธิใต้ท้องคานและฝ้าหุ้มคาน RB-03 และ RB-10 ที่พาดผ่านโถง/ห้องเปิดของ HIP",
            "sheets_status": "A6, A7, E3, C4 (S-18) · Engineering HOLD",
        },
        {
            "id": "REF30-10",
            "owner": "วิศวกรโครงสร้าง",
            "reference": " · ".join(short_rafters) if short_rafters else "ตรวจจันทันสั้นมุมปั้นหยา (jack rafters) บนเชิงชายและตะเข้สัน",
            "scope": "ทวนทางส่งแรงและรอยต่อเชื่อมจันทันสั้นที่ไม่พาดถึงคาน RB โดยถ่ายผ่านเชิงชายและตะเข้สันของ HIP",
            "sheets_status": "A7 (ตารางจุดรับหลังคา), STR-CALC · Engineering HOLD",
        },
        {
            "id": "REF30-11",
            "owner": "วิศวกรโครงสร้าง / ปฐพี",
            "reference": soil_seismic_txt,
            "scope": "ทวนผลเจาะสำรวจดินจริง ความยาวเสาเข็ม อำเภอที่ตั้ง และข้อยกเว้น/สเปกตรัมแผ่นดินไหวทั้งสองแบบ",
            "sheets_status": "STR-CALC, C3, C4, ASSUMPTION-REGISTER · Engineering HOLD",
        },
        {
            "id": "REF30-12",
            "owner": "สถาปนิก / วิศวกรสุขาภิบาล",
            "reference": "ผลโครงสร้างของ Run นี้ไม่มีระดับลดพื้นห้องน้ำและชนิดกันซึม ต้องกำหนดก่อนทำแบบก่อสร้าง",
            "scope": "ทวนระดับลดพื้นโครงสร้างกับผิวกระเบื้อง ธรณีประตู และชนิดวัสดุกันซึมห้องน้ำทั้งสองแบบ",
            "sheets_status": "FLR-PLAN-PDF, A6, PIPE-LAYOUT, BOQ-ARCH · Engineering HOLD",
        },
        {
            "id": "REF30-13",
            "owner": "ทีมประมาณราคา / วิศวกร",
            "reference": "ครอบสัน รางตะเข้ และกล่องพักสาย ดูแถวและสถานะราคาในงบของ Run นี้ ยังไม่ยืนยันรุ่นสินค้าจริง",
            "scope": "ทวนสเปกและราคาต่อหน่วยของครอบสันหลังคาปั้นหยา รางตะเข้สแตนเลส/กัลวาไนซ์ และกล่องพักสายไฟเมื่อสั่งซื้อจริง",
            "sheets_status": "BOQ-ARCH, BOQ-ELEC, ASSUMPTION-REGISTER · Engineering HOLD",
        },
        {
            "id": "REF31",
            "owner": "วิศวกรไฟฟ้า",
            "reference": ext_ref_txt,
            "scope": "รอวิศวกรระบุชนิดกันน้ำ ฝาครอบกันน้ำขณะเสียบใช้งาน และความสูงติดตั้งพ้นระดับน้ำท่วมขังตามสภาพหน้างาน",
            "sheets_status": "E4, LOAD-SCHEDULE, BOQ-ELEC · Engineering HOLD",
        },
        {
            "id": "REF34",
            "owner": "วิศวกรโครงสร้าง",
            "reference": canopy_txt,
            "scope": "ชี้ขาดกรณีแรงยกคานริมโรงรถ (สมมติฐานคานช่วงเดี่ยวรับแรงแผ่สูงสุด เทียบแรงตามเส้นทางถ่ายลงเสาที่จุดต่อ S8) ห้ามระบบเลือกค่าเอง",
            "sheets_status": "A7 (หน้า 6 และ 16), STR-CALC · Engineering HOLD",
        },
        {
            "id": "REF39",
            "owner": "วิศวกรไฟฟ้า",
            "reference": socket_text,
            "scope": "ทวนกรณีใช้อุปกรณ์ไฟฟ้ากำลังสูงพร้อมกันในครัวและห้องอเนกประสงค์ เทียบพิกัดเบรกเกอร์และสายใน SLD",
            "sheets_status": "SLD, LOAD-SCHEDULE, E4 · Engineering HOLD",
        },
        {
            "id": "REF44",
            "owner": "วิศวกรโครงสร้าง",
            "reference": f"แบบจำลองโครงเปล่ารับแรงลม {f'{wind_p:.2f} kPa' if isinstance(wind_p, (int, float)) else 'ตามจังหวัด'} · {drift_txt} · เกณฑ์ทวนการเซ h/{WIND_DRIFT_REVIEW}",
            "scope": "ทวนสมมติฐานความสติฟของโครงเสา-คานไม่คิดผนังก่อช่วยรับแรง ร่วมกับแบบจำลองแรงลมและผลผนังก่อต่อเสาสั้น",
            "sheets_status": "STR-CALC, C3, X2 · Engineering HOLD",
        },
    ]
    if near:
        packets.append({
            "id": "STR-NEAR",
            "owner": "วิศวกรโครงสร้าง",
            "reference": f"ใช้กำลังหรือการแอ่นตั้งแต่ {100 * NEAR_LIMIT:.0f}% ของพิกัด {len(near)} รายการ: {near_txt}",
            "scope": "ชิ้นส่วนที่เหลือเผื่อน้อยของแบบนี้ทุกตัว ให้วิศวกรทวนน้ำหนัก สมมติฐาน และตัดสินว่าต้องเพิ่มหน้าตัดหรือไม่",
            "sheets_status": "C4, A7, STR-CALC · Engineering HOLD",
        })
    # Keep all 13 decisions visible, but never use matching member codes from another house.
    for packet in packets:
        target = REF30_HOUSE.get(packet["id"])
        if target and (not arch or other(target)):
            packet["reference"] = other(target) or f"ยังไม่ทราบแบบบ้าน · ค่าของ Run นี้ {packet['reference']}"
    return packets


def adjudication_table_rows(packets: list[dict[str, str]]) -> list[list[str]]:
    return [
        [p["id"], p["owner"], p["reference"], p["scope"], p["sheets_status"]]
        for p in packets
    ]


__all__ = [
    "ADJUDICATION_HEADERS",
    "CROSS_FILE_HEADERS",
    "adjudication_table_rows",
    "build_cross_file_reconciliation",
    "build_engineer_adjudication_packets",
    "cross_file_table_rows",
]
