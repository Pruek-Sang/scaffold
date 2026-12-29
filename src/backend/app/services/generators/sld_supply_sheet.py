"""Installation and supply check pages of the SLD, read from the frozen branch routes and the panel model.

Conductors per circuit and the largest number of conductors in one conduit stay in separate columns.
A value without a source is written as waiting. The pages add no load, cable or price.
"""
from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING, Any

from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

from app.services.calculators.branch_route import RISER_ID, SCALE
from app.services.calculators.equipment_selection import SHOWER_CORD_MM2, SHOWER_REFERENCE, SHOWER_WATTS
from app.services.calculators.province_basis import meter_load_excess
from app.services.electrical_route_review import KINDS, route_legs, routed_circuits
from app.services.generators.document_labels import short_ids
from app.services.generators.electrical_models import ElectricalTopologyModel
from app.services.generators.pdf_fonts import get_pdf_font_name

if TYPE_CHECKING:
    from app.services.generators.sld_generator import SLDGenerator

TITLE = "SLD Installation / Supply Check"
WIRE_TYPE = "IEC01 (THW)"  # The same draft type as the circuit register of LOAD-SCHEDULE.
WAIT, KEEP, FIX = "รอข้อมูล", "ตรงกับแบบร่าง", "ต้องแก้"
INSTALL_HEADERS = ["วงจร", "งาน", "สายต่อวงจร", "ชนิดสาย", "เส้น ต่อวงจร", "เส้น สูงสุดในท่อ", "ช่วงที่กำหนดท่อ", "ท่อ มม.",
                   "เติมท่อ %", "แนวราบ (ม.)", "ระดับปลายทาง (ม.)", "กล่อง", "ข้ามชั้น", "โหลด / CB / สาย (A)"]
INSTALL_WIDTHS = [18, 52, 44, 30, 18, 24, 62, 14, 18, 34, 48, 16, 18, 42]
SUPPLY_HEADERS = ["รายการ", "ค่าจาก Run", "ผลเทียบ", "งานที่รอหรือเหตุผล"]
SUPPLY_WIDTHS = [70, 210, 40, 160]


def install_rows(electrical: dict[str, Any], geometry: dict[str, Any], topology: ElectricalTopologyModel) -> list[list[str]]:
    """One row per circuit. The governing leg is the first one that carries the peak number of conductors."""
    floors = {f["id"]: f for f in geometry["floors"]}
    devices = {d["id"]: d for d in electrical["coordination_devices"]}
    models = {c.circuit_id: c for c in topology.circuits}
    rows = []
    for circuit in routed_circuits(electrical):
        model, route = models[circuit["circuit_id"]], circuit["branch_route"]
        legs = route_legs(circuit, electrical)
        full = next(leg for leg in legs if leg["conductors"] == route["peak_conductors"])
        levels: dict[int, set[float]] = defaultdict(set)
        for uid in route["terminals"]:
            device = devices[uid]
            levels[floors[device["floor_id"]]["floor_number"]].add(float(device["mounting_height_m"]))
        runs = sorted({p[2] for s in route["segments"] if s["from"][2] == s["to"][2] for p in (s["from"], s["to"])})
        wire = "รอข้อมูล" if model.effective_ampacity_a is None else f"{model.effective_ampacity_a:g}"
        fill = "รอข้อมูล" if model.conduit_fill_pct is None else f"{model.conduit_fill_pct:.1f}"
        rows.append([
            model.circuit_id, KINDS.get(circuit["type"], model.description), model.wire_label, WIRE_TYPE,
            str(model.conductor_count), str(route["peak_conductors"]),
            f"ช่วง {full['number']} {full['from']} ถึง {full['to']}", f"{model.conduit_size_mm:g}", fill,
            " ".join(f"{z / SCALE:+.3f}" for z in runs),
            " ".join(f"ชั้น {n}: " + " ".join(f"{h:.2f}" for h in sorted(levels[n])) for n in sorted(levels)),
            str(len(route["boxes"])), RISER_ID if route["riser"] else "–",
            f"{model.current_a:.2f} / {model.breaker_a:g} / {wire}"])
    return rows


def protection_problems(topology: ElectricalTopologyModel) -> tuple[list[str], list[str]]:
    """Circuits whose load, breaker and derated wire are out of order, and circuits without a wire rating."""
    wrong, waiting = [], []
    for c in topology.circuits:
        if c.effective_ampacity_a is None:
            waiting.append(c.circuit_id)
        if c.current_a > c.breaker_a + 0.005 or (
                c.effective_ampacity_a is not None and c.breaker_a > c.effective_ampacity_a + 0.005):
            wrong.append(c.circuit_id)
    return wrong, waiting


def drop_problems(topology: ElectricalTopologyModel) -> tuple[list[str], list[str]]:
    """Circuits over their own voltage drop limit, and circuits without a drop or a route length."""
    over = [c.circuit_id for c in topology.circuits
            if c.voltage_drop_pct is not None and c.voltage_drop_pct > c.voltage_drop_limit_pct]
    waiting = [c.circuit_id for c in topology.circuits if c.voltage_drop_pct is None or c.route_length_m is None]
    return over, waiting


def supply_rows(electrical: dict[str, Any], topology: ElectricalTopologyModel) -> list[list[str]]:
    """Follow the supply from the meter to the last way. No missing rating is filled in here."""
    basis = topology.panel_basis
    bus, ways = basis["bus_rating_a"]["value"], basis["usable_ways"]["value"]
    main, load = topology.main_breaker_a, topology.main_current_a
    used = sum(len(slots) for slots in topology.panel_layout.get("circuit_slots", {}).values())
    surge = electrical.get("surge_protection")
    held = len(((surge or {}).get("place") or {}).get("spare_ways") or [])
    unplaced = topology.panel_layout.get("unplaced_circuit_ids") or []
    wrong, waiting = protection_problems(topology)
    heaters = [c for c in topology.circuits if c.load_type == "water_heater"]
    bare = [c.circuit_id for c in topology.circuits if not c.requires_rcd]
    drops = [c for c in topology.circuits if c.voltage_drop_pct is not None]
    worst = max(drops, key=lambda c: c.voltage_drop_pct or 0.0, default=None)
    over, unknown = drop_problems(topology)
    # The largest value says nothing about the other circuits, so each one is held against its own limit.
    drop_state = FIX if over else WAIT if unknown or not drops else KEEP
    phases = " ".join(f"{name} {value:.2f} A" for name, value in topology.phase_demand_currents_a.items() if value)
    ground = topology.grounding
    spare = main - load
    excess = meter_load_excess(topology.meter_label, load)
    rows = [
        ["มิเตอร์", f"{topology.meter_label} {topology.service_type}", WAIT,
         "รอผลขอใช้ไฟจากการไฟฟ้า" if not excess else
         f"โหลด {load:.2f} A เกินค่าอ้างอิง " + " ".join(f"{name} {limit:g} A" for name, limit in excess)
         + " ให้การไฟฟ้ายืนยันขนาดมิเตอร์และสายเมน"],
        ["สายป้อนมิเตอร์ถึงเมน", "ไม่มีขนาด ชนิด ระยะ และวิธีเดินใน Run", WAIT, "วิศวกรกำหนดจากระยะจริงและกระแสลัดวงจร"],
        ["เมนกับโหลด", f"CB {main:g} A โหลด {load:.2f} A เหลือ {spare:.2f} A ({spare / main * 100:.1f}%)",
         KEEP if spare >= 0 else FIX, "วิศวกรยืนยันค่าเผื่อก่อนเพิ่มโหลด"],
        ["บัสกับเมน", "ไม่มีพิกัดบัส" if bus is None else f"บัส {bus:g} A เมน {main:g} A",
         WAIT if bus is None else KEEP if bus >= main else FIX, "ยืนยันกับรุ่นตู้ที่เลือก"],
        ["โหลดรายเฟสหลังคิดดีมานด์", phases or "ไม่มีค่ารายเฟส", KEEP if phases else WAIT,
         "เฟสที่มากที่สุดใช้เทียบกับเมน" if topology.phase_count == 3 else "ระบบหนึ่งเฟส"],
        ["ช่องตู้", "ไม่มีผังช่อง" if ways is None or not used else f"ทั้งหมด {ways} ใช้ {used} "
         + (f"SPD {held} " if held else "") + f"ว่าง {ways - used - held}",
         WAIT if ways is None or not used else FIX if unplaced or used > ways else KEEP,
         "วงจรที่ยังไม่มีช่อง " + " ".join(unplaced) if unplaced and used else "ช่องว่างไม่ใช่กำลังไฟสำรอง"],
        ["โหลด CB และสาย ทุกวงจร",
         f"ตรวจ {len(topology.circuits)} วงจร" + (f" ไม่เรียงค่า {' '.join(wrong)}" if wrong else " โหลดไม่เกิน CB")
         + (f" ไม่มีพิกัดสาย {' '.join(waiting)}" if waiting else "" if wrong else " และ CB ไม่เกินพิกัดสาย"),
         FIX if wrong else WAIT if waiting else KEEP, "พิกัดสายหลังตัวคูณลดในแบบร่าง ยังไม่รวมกลุ่มท่อหน้างาน"],
        ["เครื่องทำน้ำร้อน", " , ".join(
            f"{c.circuit_id} {c.load_va:g} VA {c.current_a:.2f} A {c.breaker_display_type} {c.breaker_a:g} A"
            f" {c.wire_size_mm2:g} mm²" for c in heaters) or "ไม่มีวงจร", WAIT if heaters else "–",
         "ไม่มีในรายการของ Run" if not heaters else
         f"รุ่นเทียบ {SHOWER_REFERENCE} ใช้สาย {SHOWER_CORD_MM2:g} mm² มีสายดิน และสวิตช์ตัดสองขั้ว รอยืนยันรุ่นและ CB"
         if all(c.load_va <= SHOWER_WATTS and c.wire_size_mm2 >= SHOWER_CORD_MM2 for c in heaters) else
         "รอรุ่นเครื่อง คู่มือกำหนดพิกัด CB สาย และจุดต่อ"],
        ["ป้องกันไฟดูด", f"มี {len(topology.circuits) - len(bare)} จาก {len(topology.circuits)} วงจร"
         + (f" ไม่มี {' '.join(bare)}" if bare else ""), KEEP if not bare else WAIT, "ทดสอบเวลาตัดหลังติดตั้ง"],
        ["สายดินและหลักดิน", f"{ground['system']} / {ground['earth_electrode']} / ไม่เกิน {ground['earth_resistance_ohm']:g} ohm",
         WAIT, "รอขนาดสายหลักดิน จุดตอก และผลวัดดินหน้างาน"],
        ["แรงดันตกสูงสุด", "ไม่มีค่า" if worst is None else
         f"{worst.circuit_id} {worst.voltage_drop_pct:.3f}% "
         + ("ไม่มีระยะแนว" if worst.route_length_m is None else f"จากแนว {worst.route_length_m:g} ม.")
         + f" เกณฑ์ {worst.voltage_drop_limit_pct:g}%",
         WAIT if worst is None else FIX if worst.circuit_id in over else WAIT if worst.circuit_id in unknown else KEEP,
         "ผลของวงจรนี้เท่านั้น ยังไม่รวมสายป้อนจากมิเตอร์"],
        ["แรงดันตกเทียบเกณฑ์ ทุกวงจร",
         f"มีค่า {len(drops)} จาก {len(topology.circuits)} วงจร"
         + (f" เกินเกณฑ์ของวงจร {' '.join(over)}" if over else " ไม่พบวงจรที่เกินเกณฑ์" if drops else "")
         + (f" ข้อมูลไม่ครบ {' '.join(unknown)}" if unknown else ""),
         drop_state, "วัดถึงปลายทางที่ไกลสุดของวงจร ยังไม่รวมสายป้อนจากมิเตอร์"],
    ]
    if surge:
        cb, place = surge["breaker"], surge["place"]
        rows.append(["อุปกรณ์กันไฟกระชาก (SPD)",
                     f"{surge['type']} {surge['name']} In {surge['in_ka']} kA Imax {surge['imax_ka']} kA "
                     f"Uc {surge['uc_v']} V Up {surge['up_kv']:g} kV", KEEP, "รุ่นตั้งต้นของแบบร่าง " + " ".join(surge["holds"])])
        rows.append(["เบรกเกอร์และช่องของ SPD", f"{cb['name']} ใช้ {surge['total_modules']} โมดูล " + (
            "ยังไม่มีช่องติดกันในตู้" if place is None else
            f"แถว {place['row']} โมดูล {place['first_module']} ถึง {place['last_module']}"),
            WAIT if place is None or cb["amps"] >= main else KEEP,
            "ใช้กล่องแยกข้างตู้ หรือเลือกตู้ที่มีช่องพอ" if place is None else
            f"CB นี้ {cb['amps']} A ไม่เล็กกว่าเมน {main:g} A วิศวกรตรวจลำดับการตัด" if cb["amps"] >= main else
            "เบรกเกอร์ตามคู่มือของ SPD"])
    lost = sorted((electrical.get("unresolved_terminals") or {}).keys())
    if lost:
        rows.append(["วงจรที่ยังไม่มีแนว", " ".join(lost), WAIT, "ไม่มีระดับหรือตำแหน่งอุปกรณ์"])
    return rows


def _widths(sheet: SLDGenerator, c: pdf_canvas.Canvas, base: list[int], rows: list[list[str]], room: float) -> list[float]:
    """Keep every word whole, then share the remaining paper in the usual proportions."""
    from app.services.generators.sld_generator import SCHEDULE_PT

    least = [max(c.stringWidth(word, get_pdf_font_name(bold=index == 0), SCHEDULE_PT)
                 for index, row in enumerate(rows) for word in (row[column].split() or [""])) + 2.4 * mm
             for column in range(len(base))]
    if sum(least) > room:
        raise ValueError("SLD supply table exceeds readable paper width")
    widths = [max(low, value * room / sum(base)) for low, value in zip(least, base, strict=True)]
    excess = sum(widths) - room
    slack = sum(widths) - sum(least)
    return [w - excess * (w - low) / slack if slack else w for w, low in zip(widths, least, strict=True)]


def supply_pages(
    sheet: SLDGenerator, c: pdf_canvas.Canvas, w: float, h: float, input_data: Any, topology: ElectricalTopologyModel,
) -> list[list[tuple[str, list[str], list[float], list[list[str]]]]]:
    """Share the two tables between sheets by their measured height. Older Runs return no page."""
    electrical = (input_data.calc_results or {}).get("electrical") or {}
    if not routed_circuits(electrical):
        return []
    geometry = input_data.spec_json["architecture_geometry"]
    room = w - 44 * mm
    tables = [("การติดตั้งรายวงจร", INSTALL_HEADERS, INSTALL_WIDTHS, install_rows(electrical, geometry, topology)),
              ("ตรวจระบบจ่ายไฟจากมิเตอร์ถึงช่องสุดท้าย", SUPPLY_HEADERS, SUPPLY_WIDTHS, supply_rows(electrical, topology))]
    free = full = h - 44 * mm - 56 * mm
    pages: list[list[tuple[str, list[str], list[float], list[list[str]]]]] = [[]]
    for title, headers, base, rows in tables:
        widths = _widths(sheet, c, base, [headers, *rows], room)
        top = 12 * mm + sheet._row_height(c, headers, widths, header=True)
        heights = [sheet._row_height(c, row, widths) for row in rows]
        if pages[-1] and top + sum(heights) > free:
            pages.append([])
            free = full
        part: list[list[str]] = []
        free -= top
        for row, height in zip(rows, heights, strict=True):
            if part and height > free:
                pages[-1].append((title, headers, widths, part))
                pages.append([])
                part, free = [], full - top
            if height > free:
                raise ValueError(f"SLD supply row exceeds paper capacity: {row[0]}")
            part.append(row)
            free -= height
        pages[-1].append((title, headers, widths, part))
    return pages


def draw_supply_page(
    sheet: SLDGenerator, c: pdf_canvas.Canvas, w: float, h: float, input_data: Any, topology: ElectricalTopologyModel,
    tables: list[tuple[str, list[str], list[float], list[list[str]]]], *, index: int, count: int, sheet_index: int,
) -> None:
    from app.services.generators.sld_generator import SLD_TEXT_SIZE_PT, TEXT_COLOR, TEXT_SOFT

    c.setStrokeColor(TEXT_SOFT)
    c.setLineWidth(0.8)
    c.rect(12 * mm, 12 * mm, w - 24 * mm, h - 24 * mm, fill=0, stroke=1)
    c.setFillColor(TEXT_COLOR)
    c.setFont(get_pdf_font_name(bold=True), 23)
    c.drawCentredString(w / 2, h - 22 * mm, TITLE)
    c.setFont(get_pdf_font_name(), 17)
    c.drawCentredString(w / 2, h - 31 * mm, f"{short_ids(input_data.project_name)} | {topology.panel_id} | Page {index}/{count}")
    y = h - 36 * mm
    for title, headers, widths, rows in tables:
        c.setFillColor(TEXT_COLOR)
        c.setFont(get_pdf_font_name(bold=True), 17)
        c.drawString(22 * mm, y - 8 * mm, title)
        y -= 12 * mm + sheet._row_height(c, headers, widths, header=True)
        sheet._draw_row(c, 22 * mm, y, headers, widths, header=True)
        for row in rows:
            y -= sheet._row_height(c, row, widths)
            sheet._draw_row(c, 22 * mm, y, row, widths)
    c.setFillColor(TEXT_COLOR)
    c.setFont(get_pdf_font_name(), SLD_TEXT_SIZE_PT)
    c.drawString(22 * mm, 48 * mm, "เส้นต่อวงจรใช้คิดสายของวงจร เส้นสูงสุดในท่อรวมสายสวิตช์ช่วงร่วมและใช้กำหนดขนาดท่อ "
                                   "ระดับแนวราบเทียบระดับโครงการ ระดับปลายทางวัดจากพื้นชั้นนั้น")
    sheet._draw_title_block(c, w, h, input_data, topology, sheet_index=sheet_index)
