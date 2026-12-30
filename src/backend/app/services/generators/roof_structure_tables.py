"""Rows of the designed ring beams, tie beams, posts and seats for the A7 sheets and the review workbook."""
from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

Row = dict[str, Any]
Cells = tuple[str, ...]
RING_PANEL_HEADERS = ("รหัส", "เสาหัวท้าย", "ขนาด (มม.)", "สุทธิ (ม.)", "ใช้กำลัง")
RING_PANEL_RATIOS = (0.15, 0.31, 0.20, 0.17, 0.17)
KINDS = {"ridge": "เสาตั้งใต้สัน", "column": "เสาเหล็กบนหัวเสา"}


def _share(design: Row) -> str:
    return f"{100 * design['ratio']:.0f}%" + ("" if design["passed"] else " ไม่ผ่าน")


def _pair(row: Row, key: str, unit: str) -> str:
    return f"{row[key]:.2f} / {row[key.replace('_kn', '_capacity_kn', 1)]:.2f} {unit}"


def ring_panel_rows(ties: Iterable[Row]) -> list[Cells]:
    return [(t["code"], " ถึง ".join(t["columns"]), f"{1000 * t['width_m']:.0f}×{1000 * t['depth_m']:.0f}",
             f"{t['clear_m']:.2f}", _share(t["design"])) for t in ties]


def ring_rows(structure: Row) -> list[Cells]:
    rows: list[Cells] = []
    for ring in structure["ring_beams"]:
        d = ring["design"]
        rows.append((ring["code"], f"{d['width_mm']}×{d['depth_mm']}", d["callout"],
                     f"{ring['top_mm'] / 1000:+.3f} / {ring['bottom_mm'] / 1000:+.3f}", _pair(d, "moment_kn_m", "kN·m"),
                     _pair(d, "shear_kn", "kN"), f"{d['deflection_mm']:.1f} / {d['deflection_limit_mm']:.1f}", _share(d)))
    return rows


def steel_rows(structure: Row) -> list[Cells]:
    """Tie beams, posts and the drawn carriers with their intermediate posts."""
    rows: list[Cells] = []
    for tie in structure["tie_beams"]:
        d = tie["design"]
        rows.append((tie["code"], "คานขื่อ", d["section"], f"{tie['length_mm'] / 1000:.2f}",
                     f"รับ {tie['post']} · ปลายเข้า {' และ '.join(tie['rings'])}", f"{_pair(d, 'moment_kn_m', 'kN·m')}", _share(d)))
    for post in structure["posts"]:
        d = post["design"]
        if d:
            rows.append((post["code"], KINDS[post["kind"]], d["section"], f"{(post['top_mm'] - post['bottom_mm']) / 1000:.2f}",
                         f"ตั้งบน {post['on']} รับ {', '.join(post['members'])}",
                         f"กด {d['push_kn']:.2f} ดึง {d['pull_kn']:.2f} รับได้ {d['capacity_kn']:.2f} kN", _share(d)))
    worst: dict[tuple[str, str, int], Row] = {}
    for check in structure["member_checks"]:
        key = check["role"], check["section"], check["plies"]
        if key not in worst or check["ratio"] > worst[key]["ratio"]:
            worst[key] = check
    for (role, section, plies), check in worst.items():
        rows.append((check["id"], _role(role) + " ตัวที่ใช้กำลังมากสุด", section + (f" ×{plies}" if plies > 1 else ""),
                     " + ".join(f"{s / 1000:.2f}" for s in check["spans_mm"]), "ช่วงระหว่างจุดรับ",
                     f"แอ่น {check['deflection_mm']:.1f} / {check['deflection_limit_mm']:.1f} มม.", _share(check)))
    return rows


def _role(role: str) -> str:
    from app.services.generators.roof_support_sheets import ROLES

    return ROLES[role]


def seat_rows(structure: Row) -> list[Cells]:
    return [(s["code"], s["name"], str(s["count"]), "×".join(str(v) for v in s["plate_mm"]),
             s["bolts"] + (" ร้อยทะลุ" if s["through"] else f" ฝัง {s['embed_mm']:.0f} มม."), s["weld"].replace("x", "ยาว").replace("mm", "มม."),
             f"กด {s['push_kn']:.2f} ดึง {s['pull_kn']:.2f}", _share(s)) for s in structure["seats"]]


def gable_rows(structure: Row) -> list[Cells]:
    rows: list[Cells] = []
    for g in structure["gables"]:
        post = g["post"]
        rows.append((f"เหนือ {g['ring']}", f"{g['area_m2']:.2f} ตร.ม.",
                     f"เสาเอ็น {'×'.join(str(v) for v in post['section_mm'])} {g['post_count']} ต้น ห่าง {g['post_spacing_mm']} มม.",
                     f"ทับหลังเอียง {'×'.join(str(v) for v in g['raked_beam_mm'])} {g['raked_beam_bars']} ยาว {g['raked_beam_m']:.2f} ม.",
                     "ยึดแปทุกตัวด้วยฉาก M12", "ผ่าน" if g["passed"] else "ไม่ผ่าน"))
    for b in structure["bracing"]:
        br_codes = b.get("code_range") or f"BR-01–BR-{int(b['count']):02d}"
        rod_desc = str(b["rod"]).replace("RB12", "เหล็กกลม Ø12")
        rows.append((f"ค้ำยัน {b['plane']} ({br_codes})", f"{b['count']} เส้น",
                     f"{rod_desc} (รหัส BR แยกจากคาน ค.ส.ล. RB)",
                     f"ยาวเส้นละ {b['length_mm'] / 1000:.2f} ม. ช่วง {b['bay_mm']} มม.",
                     f"ดึง {b['tension_kn']:.2f} / {b['capacity_kn']:.2f} kN", _share(b)))
    return rows


def structure_tables(structure: Row) -> Iterator[tuple[tuple[str, str], Cells, tuple[float, ...], list[Cells]]]:
    """Title, headers, column shares and rows of each table that has something to show."""
    for titles, headers, ratios, rows in (
        (("ออกแบบคานรัดหัวเสา RB เบื้องต้น", "RING BEAM DESIGN"),
         ("รหัส", "หน้าตัด (มม.)", "เหล็กเสริม", "ระดับหลัง/ท้อง (ม.)", "โมเมนต์ / กำลัง", "แรงเฉือน / กำลัง",
          "แอ่น / ยอมให้ (มม.)", "ใช้กำลัง"), (0.07, 0.10, 0.20, 0.13, 0.145, 0.135, 0.14, 0.08), ring_rows(structure)),
        (("ออกแบบคานขื่อ เสาตั้ง และเหล็กรับหลังคา", "ROOF TIES AND POSTS"),
         ("รหัส", "ชนิด", "หน้าตัด", "ยาว (ม.)", "จุดรับ", "แรง / กำลัง", "ใช้กำลัง"),
         (0.09, 0.18, 0.15, 0.11, 0.20, 0.18, 0.09), steel_rows(structure)),
        (("แผ่นเหล็ก สลัก และรอยเชื่อมจุดรับหลังคา", "ROOF SEATS AND WELDS"),
         ("รหัส", "ตำแหน่ง", "จำนวน", "แผ่นเหล็ก (มม.)", "สลัก", "รอยเชื่อม", "แรงมากสุด (kN)", "ใช้กำลัง"),
         (0.06, 0.23, 0.07, 0.12, 0.16, 0.13, 0.15, 0.08), seat_rows(structure)),
        (("ผนังจั่วและค้ำยันหลังคา", "GABLE WALL AND ROOF BRACING"),
         ("ตำแหน่ง", "ขนาดงาน", "โครงแนวตั้ง", "โครงเอียงหรือความยาว", "การยึด / แรง", "ผล"),
         (0.12, 0.10, 0.27, 0.28, 0.15, 0.08), gable_rows(structure)),
    ):
        if rows:
            yield titles, headers, ratios, rows


def other_column_heads(roof: Row) -> str:
    """Concrete column heads that do not stop at the top of a ring beam they carry."""
    structure = roof["structure"]
    codes = {c["id"]: c["code"] for c in roof["columns"]}
    levels: dict[float, list[str]] = {}
    for key, top in structure.get("column_tops_m", {}).items():
        rings = [r["top_mm"] / 1000 for r in structure["ring_beams"] if key in r["column_ids"]]
        if key in codes and not any(abs(top - level) <= 0.001 for level in rings):
            levels.setdefault(round(top, 3), []).append(codes[key])
    return ", ".join(f"{' '.join(sorted(names))} {top:+.3f} ม." for top, names in sorted(levels.items(), reverse=True))


def structure_notes(roof: Row) -> list[str]:
    """What was designed and what an engineer still has to confirm."""
    ring, structure = roof["ring"], roof["structure"]
    worst = max(structure["ring_beams"], key=lambda r: r["design"]["ratio"])
    tops = sorted({r["top_mm"] / 1000 for r in structure["ring_beams"]})
    heads = other_column_heads(roof)
    notes = [
        "คาน RB คำนวณเบื้องต้นจากแรงจันทันชุดเดียวกับแรงลงฐานราก รวมแรงยกของลม "
        + ("ต่อเนื่องครบวง" if ring["closed"] else "ยังไม่ครบวง ต้องแก้ก่อนใช้"),
        f"ระดับหลังคาน {' และ '.join(f'{t:+.3f}' for t in tops)} ม. หัวเสาคอนกรีตหยุดที่ระดับหลังคาน"
        + (f" ยกเว้น {heads}" if heads else ""),
        f"คอนกรีต {ring['concrete_m3']:.3f} ลบ.ม. แบบหล่อ {ring['formwork_m2']:.2f} ตร.ม. เหล็กรับหลังคาเพิ่ม "
        f"{structure['steel_kg']:.2f} กก. แยกจากคานพื้น ราคาดูแผ่นงบประมาณทั้งหลัง",
        f"น้ำหนักคาน RB {ring['weight_kn']:.2f} kN รวมในแรงลงฐานรากแล้ว",
        f"ใช้กำลังมากสุด {worst['code']} {_share(worst['design'])}",
        "หน่วยแรงเหล็กรูปพรรณ 245 MPa ผนังจั่วหนา 150 มม. และแรงลมเป็นค่าสมมุติ วิศวกรต้องยืนยันก่อนใช้",
    ]
    if low := [r for r in structure["ring_beams"] if not (r.get("headroom") or {}).get("target_met", True)]:
        notes.append("คาน RB ที่ข้ามห้องเปิด ระยะสุทธิรวมฝ้าหุ้มยังต่ำกว่าเป้าของเจ้าของ "
                     + ", ".join(f"{r['code']} {r['headroom']['clear_m']:.2f}/{r['headroom']['target_m']:.2f} ม." for r in low))
    if structure["gaps"] or not structure["passed"]:
        notes.append("ยังมีรายการไม่ผ่านหรือไม่มีจุดรับ ดูตารางออกแบบ ห้ามใช้ก่อสร้าง")
    if roof["openings"]:
        tight = min(roof["openings"], key=lambda o: o["clear_mm"])
        notes.append(f"หัวช่องเปิดห่างท้องคาน RB น้อยสุด {tight['clear_mm']:.0f} มม. ที่ {tight['code']} ใต้ {tight['beam']}")
    return notes
