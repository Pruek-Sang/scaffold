"""Public cost comparables. No project unit prices or regional factors are assigned here."""
from __future__ import annotations

import copy
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import text

from app.services.electrical_choices import SPD_PRICES

BOOK_ID = UUID("02630ff2-6992-5e5c-802c-174b0eb9c21d")
_DIGEST = "c0c86d0641c738a66d99ab3f541ad6910a8ba32805bb4e3fff5cc57e3c5992d4"
_FILE = Path(__file__).resolve().parents[2] / "assets" / "boq" / "public-th-fy2570.json"


def masonry_price_snapshot() -> dict[str, Any]:
    """Mirror the preliminary wall_types rate in geometry_type_catalog_seed_v1 for frozen exports."""
    return {
        "version": "rd-2569-pr4-2.2-v1", "source": "กรมสรรพากร ปร.4 ข้อ 2.2 · อิฐมอญเต็มแผ่น",
        "url": "https://www.rd.go.th/region/06/fileadmin/067/004_pdf/pdf_2569/priceHome.pdf#page=7",
        "source_sha256": "b8b1907c65ae57417c3effd212c2d86c0ffc02aa010e9fc13f4f1dd04273a7a0",
        "code": "wall_brick_150_nonbearing", "unit": "m2", "region": "TH-CENTRAL",
        "material": 653, "labor": 195, "thickness_mm": 150, "captured_date": "2026-03-23",
        "tax_basis": "DIRECT_COST_BEFORE_FACTOR_F", "vat_basis": "ASSUMED_EXCLUDED",
    }


def septic_price_snapshot() -> dict[str, Any]:
    """OBEC printed page 54. C2013 and C2015 are already in the frozen public book."""
    return {
        "version": "obec-fy2570-septic-v1",
        "source": "สพฐ. 2570 หน้า 54 · ถังบำบัดน้ำเสียรวมแบบเกรอะและกรอง ไม่มีระบบอัดอากาศ",
        "url": "https://pattani2.go.th/web/download/1465/1794987528.pdf#page=58",
        "source_sha256": "ada422e2a748a23907fffda05a088b3b027ff062b7ffae7957d7ca3fd4f4bce6",
        "vat_basis": "VAT_INCLUDED",
        "note": "วัสดุในงานติดตั้งรวมอยู่ในค่าแรง ไม่รวมงานฐานรองรับ",
        "rates": {
            code: dict(litres=litres, material=material, labor=labor)
            for code, litres, material, labor in (
                ("C2014", 1200, 6590, 1600),
                ("C2016", 2000, 10890, 2400),
                ("C2017", 2500, 14590, 2700),
                ("C2018", 3000, 23590, 3300),
                ("C2019", 4000, 27690, 3500),
                ("C2020", 5000, 31590, 4000),
                ("C2021", 6000, 35490, 6000),
                ("C2022", 10000, 75888, 12500),
            )
        },
    }


def wet_door_price_snapshot() -> dict[str, Any]:
    """Shop prices of an 800 x 2000 mm WPC door set. The regional table has the 900 mm set only."""
    return {
        "version": "th-wpc-door-800-20261226-v1", "code": "WPC-DOOR-800x2000", "width_mm": 800, "height_mm": 2000,
        "source": "ECO-DOOR WPC 80x200 ซม. · บาน WP1 วานิชกลวัสดุ 2,490 + วงกบ HomePro 1,290 + ติดตั้ง HomePro 1,400",
        "url": "https://www.homepro.co.th/p/1110609",
        "leaf_url": ("https://www.vanichklawatsadu.com/product-page/%E0%B8%9B%E0%B8%A3%E0%B8%B0%E0%B8%95-wpc-"
                     "%E0%B8%A3-%E0%B8%99-wp1-%E0%B8%82%E0%B8%99%E0%B8%B2%E0%B8%94-80x200-%E0%B8%8B%E0%B8%A1"),
        "captured_date": "2026-12-26", "vat_basis": "VAT_INCLUDED", "material": 3780, "labor": 1400,
        "note": ("ราคาปกติหน้าร้านก่อนลด ณ 26 ธ.ค. 2569 สมมติว่ารวม VAT ไม่รวมลูกบิด บานพับ และค่าส่ง "
                 "รอยืนยันชนิดบาน"),
    }


def fan_price_snapshot() -> dict[str, Any]:
    """Shop price of the wall fan that the draft design names, with the same shop's installation service."""
    return {
        "version": "th-wall-fan-20261226-v1", "code": "ELEC-VENT-FAN", "model": "FV-20AL106", "power_w": 27.0,
        "source": "HomePro · Panasonic FV-20AL106 1,060 + บริการติดตั้งพัดลมดูดอากาศผนัง 1,425",
        "url": "https://www.homepro.co.th/p/1247491", "labor_url": "https://www.homepro.co.th/p/7000124",
        "captured_date": "2026-12-26", "vat_basis": "VAT_INCLUDED", "material": 1060, "labor": 1425,
        "note": ("ราคาหน้าร้าน ณ 26 ธ.ค. 2569 สมมติว่ารวม VAT ไม่รวมฝาครอบภายนอก "
                 "รอยืนยันค่าช่องเจาะผนังและทับหลังกับช่าง"),
    }


def equipment_price_snapshot(edition: int = 5) -> dict[str, Any]:
    """Shop prices of the site valves, the heater installation and the extra work of a split air conditioner.

    Editions 1 and 2 stay readable for Runs that froze them. Edition 2 names the heater that is still sold. Edition 3
    also names the heater that the catalogue price belongs to, because it is another model of the same power. Edition 4
    adds the internet, television and camera cabling of the communication layout and the surge protection.
    Edition 5 uses the single-piece conduit price and bills Cat6 labour only on endpoints with Cat6.
    """
    heater = {1: ("DH-3WL1TW", "2,277")}.get(edition, ("DH-3WL2TW", "2,390"))
    heater_note = (
        f"รุ่นที่เขียนในแบบ Panasonic {heater[0]} ราคาหน้าร้าน {heater[1]} บาทต่อเครื่อง "
        "ยอดโครงการยังใช้ราคาเครื่อง 3,500 W ในแคตตาล็อก รอเลือกรุ่นจริง")
    if edition >= 3:
        heater_note = (
            "ราคาเครื่องในยอดโครงการเป็นของ TURBORA P3500 3,500 W (HomePro 291915) ไม่ใช่รุ่นเทียบในแบบ "
            f"Panasonic {heater[0]} ที่หน้าร้าน {heater[1]} บาท ให้เลือกรุ่นเดียวก่อนสั่งซื้อ")
    shop = "https://www.homepro.co.th/p/"
    adapter = 245  # THAI PP-R D32 x 1 in. male adapter, two for each valve on the pump line.
    cooling = "https://showddair.com/%E0%B8%95%E0%B8%B4%E0%B8%94%E0%B8%95%E0%B8%B1%E0%B9%89%E0%B8%87%E0%B9%81%E0%B8%AD%E0%B8%A3%E0%B9%8C/"
    labour = "แรงประมาณ 30% ของวัสดุ"
    return {
        "version": "th-equipment-20261229-v5" if edition == 5 else f"th-equipment-20261226-v{edition}",
        "captured_date": "2026-12-29" if edition == 5 else "2026-12-26", "vat_basis": "VAT_INCLUDED",
        "note": "ราคาหน้าร้าน ณ 26 ธ.ค. 2569 สมมติว่ารวม VAT รอใบเสนอราคา",
        # Mark, pipe size, material and note. A drafted valve of another size stays without a price.
        "valves": {
            "V-01": {"dn_mm": 25, "material": 205, "source": "HomePro · บอลวาล์ว SANWA 3/4 นิ้ว", "url": shop + "8802",
                     "note": f"ไม่รวมข้อต่อเกลียวปลายท่อ {labour}"},
            "V-04": {"dn_mm": 32, "material": 285 + 2 * adapter, "url": shop + "8805",
                     "source": "HomePro · บอลวาล์ว SANWA 1 นิ้ว + ข้อต่อเกลียวนอก PP-R D32 2 ตัว (p/232474)", "note": labour},
            "CV-01": {"dn_mm": 32, "material": 285 + 2 * adapter, "url": shop + "1053077",
                      "source": "HomePro · เช็ควาล์วสปริง SANWA 1 นิ้ว + ข้อต่อเกลียวนอก PP-R D32 2 ตัว (p/232474)",
                      "note": labour},
        },
        "heater_install": {"power_w": 3500, "amount": 1140, "url": shop + "1271936",
                           "source": "HomePro · บริการติดตั้งเครื่องทำน้ำอุ่น 3,000–6,000 W",
                           "note": heater_note},
        "grease_trap": {"material": 1350, "labor": 750, "url": shop + "1173094", "litres": 30,
                        "source": "HomePro · ถังดักไขมัน DEXZON PP 30 ลิตร + บริการติดตั้งใต้ซิงก์ (p/7002398)",
                        "note": "ASSUMED ขนาด 30 ลิตร รอตรวจอัตราน้ำทิ้งของซิงก์และที่ว่างในตู้"},
        # The upper end of each quoted range, because the site has not been surveyed.
        "cooling": {"included_pipe_m": 4.0, "pipe_per_m": {"9000": 800, "12000": 900, "18000": 1000, "24000": 1000},
                    "base": 600, "url": cooling, "source": "Showddair · ค่าท่อแอร์ส่วนเกิน 4 ม. และชุดขารอง",
                    "note": "ใช้ค่าบนของช่วงราคาที่ร้านแจ้ง รวมติดตั้ง"},
        **({"communication": _communication_rates(shop, edition), "surge": copy.deepcopy(SPD_PRICES)} if edition >= 4 else {}),
    }


def _communication_rates(shop: str, edition: int) -> dict[str, Any]:
    """Shop prices read on 29 December 2026. Camera, recorder and WiFi units are left to the owner."""
    work = "https://fastwork.co/user/pentalaksolution/lan-cable-installation-77853693"
    read = "ราคาหน้าเว็บ 29 ธ.ค. 2569"
    return {
        "rack": {"amount": 2500, "url": "https://www.jib.co.th/web/product/readProduct/43614",
                 "source": "JIB · ตู้แร็ค 6U MAP M1-64506GL",
                 "note": "ราคาล่าสุดของร้าน 3 ธ.ค. 2568 ของหมดชั่วคราว ไม่รวมสวิตช์และแผงพักสาย"},
        # Two jacks at 395 baht and one cover at 24 baht.
        "outlet": {"amount": 814, "url": shop + "1123277",
                   "source": "HomePro · เต้ารับ CAT6 WEG24886 2 ตัว + หน้ากาก WEG6802WK (p/53301)",
                   "note": f"{read} ไม่รวมกล่องฝัง"},
        "cable": {"box_amount": 5500, "box_m": 305, "url": "https://www.jib.co.th/web/product/readProduct/47846",
                  "source": "JIB · สาย Cat6 LINK US-9106A กล่อง 305 ม.", "note": f"{read} เฉลี่ยต่อเมตร"},
        "conduit": {"length_amount": 45 if edition == 5 else 62, "length_m": 2.92, "url": shop + "1067057",
                    "source": ("HomePro · ท่อ PVC ขาว ตราช้าง NPI 20 มม. ยาว 2.92 ม. SKU 1067057"
                            if edition == 5 else "HomePro · ท่อ PVC ขาว SCG 20 มม. ยาว 2.92 ม."),
                    "note": ("ราคาอ้างอิง 1 เส้น ไม่ใช้ส่วนลดจำนวนมาก ไม่รวมข้อต่อ รอยืนยันราคาในพื้นที่"
                          if edition == 5 else "ราคาตั้งจากหน้าหมวดสินค้า 29 ธ.ค. 2569 ไม่รวมข้อต่อ")},
        "work": {"amount": 1500, "included_m": 20, "extra_per_m": 20, "url": work,
                 "source": "Fastwork · เดินสาย Cat6 ร้อยท่อ PVC 1/2 นิ้ว ต่อจุด",
                 "note": f"{read} กรุงเทพและปริมณฑล ต้นทางไม่ระบุว่ารวมวัสดุ จึงคิดเป็นค่าแรงล้วน อาจสูงกว่าจริง"},
    }


def site_parts_price_snapshot() -> dict[str, Any]:
    """Cleanouts, traps, flexible joints and the pump bypass. SCG list prices of 1 May 2025 and shop prices."""
    scg = "https://npi-pipe.com/file_pdf/library_19/778LP-SCG%20PIPE-1-MAY-2025_small.pdf#page="
    shop = "https://www.homepro.co.th/p/"
    rings = "https://www.onestockhome.com/th/articles/septic-pit-guide"
    valves = equipment_price_snapshot()["valves"]
    return {
        "version": "th-site-parts-20261229-v1", "captured_date": "2026-12-29", "vat_basis": "VAT_INCLUDED",
        "note": "ราคาตั้ง SCG 1 พ.ค. 2568 และราคาหน้าร้าน 29 ธ.ค. 2569 แรงประมาณ 30% ของวัสดุ รอใบเสนอราคา",
        "valves": {"V-05": valves["V-04"], "CV-02": valves["CV-01"]},
        "rates": {
            # Wye 193.50, 45 degree elbow 84.60 and the 250 baht brass cap.
            "CLEANOUT-100": {"material": "528.10", "url": shop + "1284193",
                             "source": "SCG 2568 · วาย 4 นิ้ว 193.50 + ข้องอ 45° 84.60 + HomePro ฝาล้างท่อทองเหลือง SCG 4 นิ้ว 250"},
            "P-TRAP-50": {"material": "266.00", "source": "SCG 2568 · พีแทรฟมีช่องระบาย 2 นิ้ว", "url": scg + "21"},
            "FLEX-100": {"material": "287.00", "source": "HomePro · ข้อต่ออ่อน DOS 4 นิ้ว ยาว 200 มม.",
                         "url": shop + "1190548"},
            "SOAKAWAY-RING-100": {"material": "352.00", "source": "OneStockHome 22 ธ.ค. 2569 · วงบ่อ 100x30 ซม.", "url": rings},
            "SOAKAWAY-LID-100": {"material": "290.00", "source": "OneStockHome 22 ธ.ค. 2569 · ฝาวงบ่อ 100 ซม. ไม่มีรู",
                                 "url": rings},
            "PIPE-PVC-50": {"pipe_code": "SAN-PVC-2"}, "PIPE-PVC-100": {"pipe_code": "SAN-PVC-4"},
        },
    }


def unbilled_price_snapshot(edition: int = 3) -> dict[str, Any]:
    """Rates of the work that the model measures and no bill row carries. Codes without an amount use the regional book.

    The upper end of a quoted range is used, because the site has not been surveyed. Editions 1 and 2 stay readable
    for Runs that froze them. Edition 2 adds the terrace waterproofing, the entry porch and the timber look cladding.
    Edition 3 enables automatic comparable pricing for piles (any design safe load) and site pipes, and adds dated
    comparable rates for roof ridge/hip flashing, valley gutters and electrical junction boxes.
    """
    book: dict[str, Any] = {
        "version": f"th-unbilled-20261227-v{edition}" if edition <= 2 else f"th-unbilled-20261230-v{edition}",
        "captured_date": "2026-12-27" if edition <= 2 else "2026-12-30",
        "vat_basis": "ASSUMED_EXCLUDED",
        "note": "ราคากลางเบื้องต้น ต้นทางไม่ระบุ VAT สมมติว่ายังไม่รวม รอใบเสนอราคา",
        "regional": {
            "unbilled.gable_wall": "ARCH-WALL-AAC-150", "unbilled.short_column": "STR-CONC-240",
            "unbilled.lintel": "STR-CONC-240", "unbilled.lintel_bars": "STR-DB12-SD40",
            "unbilled.ring_concrete": "STR-CONC-240", "unbilled.ring_forms": "STR-FORMWORK",
            "unbilled.ring_bars": "STR-DB12-SD40", "unbilled.roof_steel": "STR-ROOF-C100",
        },
        # Material, nominal size and the rate code of the pipe outside the house. Fittings and digging are extra.
        "site_pipes": {
            "unbilled.site_drain": ["PVC", 100, "SAN-PVC-4"], "unbilled.site_supply": ["PPR", 32, "CMU-1"],
            "unbilled.site_incoming": [None, 25, "SAN-PVC-1"],
        },
        # Driving is one charge per site: a minimum, then a rate per pile up to the quoted ceiling.
        "pile": {"code": "PILE-I22-21", "safe_load_kn": 152.2, "material": 4410, "driving_min": 28800,
                 "driving_each": 1920, "driving_max": 80500, "url": "https://www.theeraphong.com/pile",
                 "source": "ธีรพงศ์ · เสาเข็ม I-22 มอก. ยาว 21 ม. 210 บาท/ม. และค่าตอกเหมา 17 ธ.ค. 2569",
                 "note": "เข็มสมมติ I-22 ยาว 21 ม. ความยาวจริงรอผลเจาะดิน ค่าตอกเกิน 15 ต้นประมาณจากอัตราเฉลี่ยของช่วงแรก"},
        "rates": {
            "unbilled.guard_bars": {
                "code": "GUARD-SS304-BARS", "material": 3500, "labor": 0,
                "url": ("https://xn--72cah9babzabbb7izaee1edcdcd0nhh25aiaihjj7qqb.com/?p=%E0%B8%82%E0%B9%89%E0%B8%AD"
                        "%E0%B8%A1%E0%B8%B9%E0%B8%A5%E0%B8%9A%E0%B8%97%E0%B8%84%E0%B8%A7%E0%B8%B2%E0%B8%A1&post_id=12"),
                "source": "ตารางราคาราวสเตนเลส 304 ซี่ตั้ง 2569 · ตัวอย่างรวมติดตั้ง 8,000–14,000 บาทต่อ 4 ม.",
                "note": "ใช้ค่าบนของช่วง รวมติดตั้ง รอยืนยันเสา แผ่นฐาน และสมอตามแบบ"},
            "unbilled.guard_glass": {
                "code": "GUARD-LAMINATED", "material": 13000, "labor": 0,
                "url": ("https://www.trump-glass.com/%E0%B8%A3%E0%B8%B2%E0%B8%84%E0%B8%B2%E0%B8%A3%E0%B8%B2%E0%B8%A7"
                        "%E0%B8%9A%E0%B8%B1%E0%B8%99%E0%B9%84%E0%B8%94%E0%B8%81%E0%B8%A3%E0%B8%B0%E0%B8%88%E0%B8%81-"
                        "%E0%B9%80%E0%B8%A1%E0%B8%95%E0%B8%A3%E0%B8%A5%E0%B8%B0/"),
                "source": "Trump Glass · ราวกระจกลามิเนต 11,000–13,000 บาท/ม. ประกาศปี 2565",
                "note": "ใช้ค่าบนของช่วง ราคาปี 2565 ไม่ระบุว่ารวมติดตั้งหรือไม่"},
            "unbilled.site_chamber": {
                "code": "CHAMBER-600", "material": 1210, "labor": 363, "url": "https://www.homepro.co.th/p/1294203",
                "source": "HomePro · บ่อพักคอนกรีต IQC 60 x 60 x 65 ซม. 1,210 บาท",
                "note": "แรงประมาณ 30% ของวัสดุ ไม่รวมฝาบ่อ งานขุด และค่าขนส่ง"},
            "unbilled.drive": {
                "code": "DRIVE-CONC-100", "material": 600, "labor": 0, "url": "https://www.theeraphong.com/pour-concrete",
                "source": "ธีรพงศ์ · เทพื้นคอนกรีตหนา 10 ซม. พร้อมไวร์เมช เริ่ม 600 บาท/ตร.ม. ปี 2569",
                "note": "ASSUMED ผิวคอนกรีตหนา 100 มม. หน้าเดียวกันลงราคา 300–1,000 บาท รอชนิดผิวและระดับดินจริง"},
        },
    }
    if edition == 1:
        return book
    book["regional"]["unbilled.porch"] = "STR-CONC-240"
    book["rates"].update({
        # 985 baht for 23 kg at the maker's upper use of 4 kg/m2 for two coats.
        "unbilled.terrace_seal": {
            "code": "SEAL-CEMENT-2MM", "material": 172, "labor": 52, "url": "https://www.homepro.co.th/p/275187",
            "source": "HomePro · ซีเมนต์กันซึม LANKO 226 23 กก. 985 บาท ใช้ 4 กก./ตร.ม. สองรอบหนา 2 มม. ตามเอกสาร Sika",
            "note": "ASSUMED กันซึมใต้กระเบื้อง แรงประมาณ 30% ของวัสดุ ราคารวม VAT แล้วแต่คิดซ้ำไว้เผื่อ รอเลือกระบบ"},
        "unbilled.cladding": {
            "code": "CLAD-WPC-EXT", "material": 1290, "labor": 387, "url": "https://www.infinitefloor.net/WALLBOARD.html",
            "source": "Infinite Floor · ไม้เทียม WPC ติดผนังภายนอก รุ่น WB ราคาปกติ 1,290 บาท/ตร.ม. ธ.ค. 2569",
            "note": "ASSUMED แรงประมาณ 30% ของวัสดุ ไม่รวมโครงคร่าว อุปกรณ์ และค่าส่ง รอเลือกวัสดุ"},
    })
    if edition == 2:
        return book
    book["auto_comparable"] = True
    # Editions 1 and 2 remain unchanged. The terrace rate already includes tax.
    book["rates"]["unbilled.terrace_seal"].update(
        vat_basis="VAT_INCLUDED",
        note="ASSUMED กันซึมใต้กระเบื้อง ราคาอ้างอิงรวม VAT แล้ว สมมติค่าแรง 30% ของวัสดุรวม VAT ตามฐานเดียวกัน",
    )
    obec = "https://pattani2.go.th/web/download/1465/1794987528.pdf#page="
    book["accessories"] = {
        "unbilled.roof_ridge_cap": {
            "code": "B1076", "material": 185, "labor": 51, "url": f"{obec}24",
            "source": "สพฐ. 2570 หน้า 24 B1076 · ครอบมุมอะลูซิงค์สี 0.40 มม. ขึ้นไป",
            "note": "ASSUMED ครอบสันและครอบตะเข้สันตามแนวหลังคาจริง เปลี่ยนสเปกและราคาได้เมื่อได้ใบเสนอราคา"},
        "unbilled.roof_valley_gutter": {
            "code": "B1111", "material": 720, "labor": 25, "url": f"{obec}25",
            "source": "สพฐ. 2570 หน้า 25 B1111 · รางสเตนเลส 5 นิ้ว หนา 1 มม. รวมขอรัดราง",
            "note": "ASSUMED รางตะเข้ตามแนวรางหลังคาจริง เทียบรางสเตนเลส 5 นิ้ว รอยืนยันรายละเอียดและใบเสนอราคา"},
        "unbilled.junction_box": {
            "code": "JBOX-4X4", "material": 55, "labor": 25, "url": "https://www.homepro.co.th/p/1006378",
            "source": "HomePro · บ็อกซ์เหล็กสี่เหลี่ยม 4x4 นิ้วพร้อมฝาปิดและข้อต่อท่อ (ประมาณการ)",
            "note": "ASSUMED บ็อกซ์พักสายและต่อแยกสายตามจุดโคมและวงจรหลัก เปลี่ยนราคาได้เมื่อยืนยันแบบติดตั้งจริง"},
    }
    if edition == 3:
        return book
    # Edition 4 adds exterior storm drainage PVC DN100 pipes (RD-xx) and storm catch basins/chambers (RC-xx).
    book["site_pipes"]["unbilled.site_storm"] = ["PVC", 100, "SAN-PVC-4"]
    book["rates"]["unbilled.site_storm_chamber"] = {
        "code": "STORM-CHAMBER-600", "material": 1210, "labor": 363, "url": "https://www.homepro.co.th/p/1294203",
        "source": "HomePro · บ่อพักคอนกรีต IQC 60 x 60 x 65 ซม. 1,210 บาท (เทียบบ่อพักน้ำฝน RC-xx)",
        "note": "ASSUMED บ่อพักท่อน้ำฝนนอกบ้าน แรงประมาณ 30% ของวัสดุ ไม่รวมฝาตะแกรง งานขุด และค่าขนส่ง",
    }
    return book


def ceiling_price_snapshot() -> dict[str, Any]:
    """Separate comparable ceiling rates for dry (CF1), moisture-resistant wet (CF1-M) and vented exterior ceilings."""
    obec = "https://pattani2.go.th/web/download/1465/1794987528.pdf#page="
    return {
        "version": "obec-fy2570-ceiling-v1", "source_date": "2026-10-26", "vat_basis": "ASSUMED_EXCLUDED",
        "source_sha256": "ada422e2a748a23907fffda05a088b3b027ff062b7ffae7957d7ca3fd4f4bce6",
        "note": ("ASSUMED แยกราคาฝ้าเพดานตามสภาพห้อง (CF1 แผ่นมาตรฐาน / CF1-M แผ่นทนชื้น / ฝ้าไฟเบอร์ซีเมนต์ภายนอก) "
                 "ต้นทาง สพฐ. 2570 ไม่ระบุ VAT สมมติว่ายังไม่รวม เปลี่ยนราคาได้เมื่อยืนยันรุ่นวัสดุ"),
        "rates": {
            "CEIL-GYP9-STD": {
                "environment": "interior_dry", "tag_suffix": "", "obec_row": "B2011",
                "material": 287, "labor": 77, "unit": "m2", "url": f"{obec}26",
                "source": "สพฐ. 2570 หน้า 26 B2011 · ฝ้ายิปซัม 9 มม. โครงโลหะ (ห้องแห้ง · CF1)",
            },
            "CEIL-GYP9-MOIST": {
                "environment": "interior_humid", "tag_suffix": "-M", "obec_row": "B2013",
                "material": 330, "labor": 77, "unit": "m2", "url": f"{obec}26",
                "source": "สพฐ. 2570 หน้า 26 B2013 · ฝ้ายิปซัมทนชื้น 9 มม. โครงโลหะ (ห้องเปียก · CF1-M)",
            },
            "CEIL-FC4-VENTED": {
                "environment": "exterior_sheltered", "tag_suffix": "", "obec_row": "B2019",
                "material": 277, "labor": 77, "unit": "m2", "url": f"{obec}27",
                "source": "สพฐ. 2570 หน้า 27 B2019 · ฝ้าไฟเบอร์ซีเมนต์ 4 มม. เซาะร่องระบายอากาศ",
            },
        },
    }


def breaker_price_snapshot() -> dict[str, Any]:
    """Shop prices of the DIN rail RCBO that the regional rate describes, by rating. Labour stays regional."""
    shop = "https://www.onestockhome.com/th/products/"
    return {
        "version": "th-rcbo-din-20261228-v1", "captured_date": "2026-12-28", "vat_basis": "VAT_EXCLUDED",
        "code": "ELEC-RCBO-DIN",
        "protection": {"type": "RCBO 30mA", "poles": 1, "ic_ka": 6, "requires_rcd": True},
        "note": ("ราคาหน้าร้านก่อน VAT ณ 28 ธ.ค. 2569 เทียบ 1 ขั้วกับ 1P+N Type AC กว้าง 2 โมดูล "
                 "ค่าแรงใช้อัตราภาค รอยืนยันรุ่นให้เข้ากับตู้"),
        "rates": {
            str(amps): {"material": 2428.04, "url": f"{shop}{page}/rcbo-type-ac-abb-1-pole-{amps}a-ds201_abb",
                        "source": f"OneStockHome · ABB DS201 1P+N {amps} A 30 mA 6 kA 2,428.04 บาท"}
            for amps, page in ((6, 99946077), (10, 29314953), (16, 98319576))
        },
    }


def panel_price_snapshot(edition: int = 2) -> dict[str, Any]:
    """Comparable main panels with their main breaker, by final phase count and main rating. Branches are extra.

    Edition 1 prices plug-on panels by way and stays readable for Runs that froze it. Edition 2 adds DIN rail
    enclosures with as many modules as the drawn ones. Their ways are the two-module places that rows of 18 leave
    beside a main of three modules.
    """
    obec = "https://pattani2.go.th/web/download/1465/1794987528.pdf"
    retailer = "https://trp.co.th/downloads/2024/2024SCHNEIDER.pdf"
    book: dict[str, Any] = {
        "version": "th-main-panel-20261226-v1", "captured_date": "2026-12-26", "vat_basis": "ASSUMED_EXCLUDED",
        "note": ("ASSUMED ตู้เทียบเคียงพร้อมเบรกเกอร์เมน ไม่ใช่รุ่นที่เขียนในแบบ ไม่รวมเบรกเกอร์ย่อย "
                 "ต้นทางไม่ระบุ VAT สมมติว่ายังไม่รวม รอใบเสนอราคาตามรุ่นจริง"),
        "source_sha256": {
            obec: "ada422e2a748a23907fffda05a088b3b027ff062b7ffae7957d7ca3fd4f4bce6",
            retailer: "ce32ba05452a0af45157ad57cc7d956cf482d705f3b1fa82a5ced416f208cc56",
        },
        "rates": {
            "ELEC-MDB-3PH-40A": dict(
                phase_count=3, main_breaker_a=40, ways=24, material=9877 + 7650, labor=1200,
                source=("ตู้ 24 ช่อง สพฐ. 2570 หน้า 60 D3006 วัสดุ 9,877 ค่าแรง 1,200 + เมน 3P 40 A EZC100H3040 "
                        "Schneider Retailer 2024 หน้า C13 7,650"),
                url=f"{obec}#page=64"),
            "ELEC-MDB-1PH-80A": dict(
                phase_count=1, main_breaker_a=80, ways=18, material=5100 + 3100, labor=900,
                source=("ตู้ 18 ช่อง S9HCL118 5,100 + เมน 2P 80 A QO280MBXT 3,100 Schneider Retailer 2024 หน้า C03 C07 "
                        "+ ค่าแรงเทียบตู้ 14 ช่อง สพฐ. 2570 หน้า 60 D3003 900"),
                url=retailer),
        },
    }
    if edition == 1:
        return book
    book.update(version="th-main-panel-20261228-v2", captured_date="2026-12-28")
    din_note = ("ASSUMED ตู้ DIN เทียบเคียงที่จำนวนโมดูลเท่าแบบ พร้อมราคาเมนพิกัดเดียวกัน ไม่ใช่รุ่นที่เขียนในแบบ "
                "ไม่รวมเบรกเกอร์ย่อย ราคาเมนไม่ระบุ VAT สมมติว่ายังไม่รวม รอใบเสนอราคาตามรุ่นจริง")
    shop = "https://th.rs-online.com/web/p/consumer-units/"
    book["din_rates"] = {
        code: {**book["rates"][code], "ways": ways, "modules": modules, "material": material, "url": f"{shop}{page}",
               "source": f"RS Thailand · ตู้ ABB Mistral65 {parts}", "note": din_note}
        for code, ways, modules, material, page, parts in (
            ("ELEC-MDB-3PH-40A", 34, 72, 16824.19, 8111919,
             "1SL1209A00 72 โมดูล 9,174.19 ก่อน VAT + เมน 3P 40 A EZC100H3040 Schneider Retailer 2024 หน้า C13 7,650 "
             "+ ค่าแรงเทียบ สพฐ. 2570 D3006 1,200"),
            ("ELEC-MDB-1PH-80A", 16, 36, 6964.55, 8111909,
             "1SL1205A00 36 โมดูล 3,864.55 ก่อน VAT + เมน 2P 80 A QO280MBXT Schneider Retailer 2024 หน้า C07 3,100 "
             "+ ค่าแรงเทียบ สพฐ. 2570 D3003 900"),
        )
    }
    return book


def floor_price_snapshot() -> dict[str, Any]:
    """Assumed floor of each room use, OBEC printed pages 25 and 26. Printed code B3027 occurs on both pages."""
    book = "https://pattani2.go.th/web/download/1465/1794987528.pdf#page="
    return {
        "version": "obec-fy2570-floor-v1", "source_date": "2026-10-26", "vat_basis": "ASSUMED_EXCLUDED",
        "source_sha256": "ada422e2a748a23907fffda05a088b3b027ff062b7ffae7957d7ca3fd4f4bce6",
        "note": ("ASSUMED วัสดุตั้งต้น เปลี่ยนได้ใน Brief ต้นทางไม่ระบุ VAT สมมติว่ายังไม่รวม "
                 "ต้นทางไม่ระบุค่ากันลื่น ค่า R เป็นข้อกำหนดที่ต้องยืนยันกับรุ่นจริง"),
        "rates": {
            code: dict(use=use, material=material, labor=labor, url=f"{book}{page + 4}",
                       source=f"สพฐ. 2570 หน้า {page} {row}{slip}")
            for code, use, row, page, material, labor, slip in (
                ("FLOOR-SPC-5MM", "FL1", "B3027", 26, 490, 123, ""),
                ("FLOOR-PORCELAIN-12X24-R10", "FL2", "B3016", 25, 453, 221, " · ต้องได้ R10"),
                ("FLOOR-WASHED-GRAVEL", "FL3", "B3008", 25, 491, 108, " · รอระบุค่ากันลื่น"),
                ("FLOOR-PORCELAIN-12X12-R11", "FL4", "B3014", 25, 327, 188, " · ต้องได้ R11"),
            )
        },
    }


@lru_cache(maxsize=1)
def _edition() -> dict[str, Any]:
    raw = _FILE.read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != _DIGEST:
        raise ValueError("Unknown public price edition")
    book: dict[str, Any] = json.loads(raw)
    if book["id"] != str(BOOK_ID) or not book["items"]:
        raise ValueError("Missing public price edition")
    return book


def _snapshot(origin: str, rates: dict[str, float]) -> dict[str, Any]:
    return {"id": str(BOOK_ID), "version": _edition()["version"], "status": "REFERENCE_ONLY",
            "sha256": _DIGEST, "origin": origin, "rates": rates}


def bundled_snapshot() -> dict[str, Any]:
    return _snapshot("bundled", {code: item["rate"]["unit_price_thb"] for code, item in _edition()["items"].items()})


async def resolve_public_snapshot(db: Any) -> dict[str, Any]:
    """Freeze the actual database prices. Only an absent book allows the published copy."""
    rows = (await db.execute(text("""
        SELECT b.version, b.is_active AS active, e.code, e.unit, e.name, e.kind,
               e.is_active AS entry_active, i.unit_price, i.currency, i.source_meta
          FROM bim.price_books b
          LEFT JOIN bim.price_book_items i ON i.price_book_id = b.id
          LEFT JOIN bim.catalog_entries e ON e.id = i.catalog_entry_id
         WHERE b.id = :book_id
    """), {"book_id": BOOK_ID})).mappings().all()
    if not rows:
        return bundled_snapshot()
    edition = _edition()
    rates: dict[str, float] = {}
    for row in rows:
        code = row["code"]
        item = edition["items"].get(code)
        if (not item or code in rates or row["version"] != edition["version"]
                or row["active"] is not False or row["entry_active"] is not False
                or row["kind"] != "preliminary" or row["currency"] != "THB"
                or row["source_meta"] != item or row["name"] != item["name_th"]
                or row["unit"] != item["rate"]["unit"]
                or row["unit_price"] != Decimal(str(item["rate"]["unit_price_thb"]))):
            raise ValueError(f"Invalid public reference rate: {code}")
        rates[code] = float(row["unit_price"])
    if rates.keys() != edition["items"].keys():
        raise ValueError("Incomplete public reference book")
    return _snapshot("database", rates)


# The frozen edition was written beside two houses. Any house reads the same rows, so the wording is general here.
_WORDING = {
    "C2066": {"note": "เทียบกับวงจรปั๊มของบ้าน รอกราฟ Q–H"},
    "C2067": {"note": "เทียบกับวงจรปั๊มของบ้าน รอกราฟ Q–H"},
    "C2039": {"note": "ตรวจรุ่นและฐานรอง"},
    "C2040": {"note": "ตรวจรุ่นและฐานรอง"},
    "E1017": {"note": "รวมติดตั้ง เทียบเมื่อขนาดตรงกับแบบ"},
    "A5014": {"note": "ใช้เมื่อแบบมีเหล็กขนาดนี้"},
    "A5015": {"note": "ใช้เมื่อแบบมีเหล็กขนาดนี้"},
    "B1065": {"note": "ไม่ยืนยันฉนวน PU หรือทรงหลังคาของแบบ"},
    "B8006": {"name": "ปูกระเบื้องขั้นบันได"},
}


def public_rates(snapshot: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Reproduce a saved run without a new lookup or a change of source."""
    if (not isinstance(snapshot, dict) or snapshot.get("origin") not in ("database", "bundled")
            or snapshot != {**bundled_snapshot(), "origin": snapshot["origin"]}):
        raise ValueError("Public rates do not match the saved edition")
    rates = {}
    for code, item in _edition()["items"].items():
        rate = item["rate"]
        rates[item["ref_key"]] = {
            "name": item["name_th"], "unit": item["unit_th"], "price": snapshot["rates"][code],
            "material": rate["material_thb"], "labor": rate["labor_thb"], "basis": item["price_basis"],
            "vat": {"VAT_INCLUDED": "รวม VAT", "VAT_EXCLUDED": "แยก VAT", "UNCONFIRMED": "รอตรวจ VAT"}[item["vat_basis"]],
            "source": item["source_name_th"], "date": item["source_date"], "url": item["source_url"],
            "note": item["note_th"], **_WORDING.get(item["ref_key"], {}),
        }
    return rates


# The regional match already checked the quantity lineage, specification and unit.
# These codes nominate alternatives per source unit, never interchangeable products.
_CHOICES = {
    "ARCH-PLAST-EXT": ("m2", ("B6000-EX", "B6003-EX", "B10000")),
    "ARCH-PLAST-INT": ("m2", ("B6000-IN", "B6003-IN", "B10001")),
    "ARCH-ROOF-MS40": ("m2", ("B1065",)),
    "ARCH-SOFFIT-V3": ("m2", ("B2019",)),
    "ARCH-CEIL-GYP9": ("m2", ("B2011", "B2013")),
    "ARCH-DOOR-D03": ("each", ("RMUTT-D", "B7174", "B7177")),
    "STR-CONC-240": ("m3", ("A4006",)),
    "STR-FORMWORK": ("m2", ("A3008",)),
    "STR-RB9-SR24": ("kg", ("A5001",)),
    "STR-DB12-SD40": ("kg", ("A5012",)),
    "STR-DB16-SD40": ("kg", ("A5013",)),
    "STR-DB20-SD40": ("kg", ("A5014",)),
    "STR-DB25-SD40": ("kg", ("A5015",)),
    "HVAC-AC-09K": ("each", ("DDC-9K",)),
    "HVAC-AC-12K": ("each", ("E1017",)),
}


def comparable_codes(row: dict[str, Any], source: dict[str, Any]) -> list[str]:
    if row.get("status") != "UNPRICED" or row.get("amount") is not None:
        return []
    code = (row.get("regional_reference") or {}).get("code")
    if not isinstance(code, str):
        return []
    if code == "ELEC-RCBO-DIN" and row["unit"] == "each" and row["quantity"] == 1:
        protection = source.get("required_protection")
        if protection == {"rating_a": 16, "poles": 1, "ic_ka": 6, "type": "RCBO 30mA", "requires_rcd": True}:
            return ["ALRO-16"]
    choice = _CHOICES.get(code)
    return list(choice[1]) if choice and row["unit"] == choice[0] else []


def public_comparison(spec, calc, pending, by_id, holds):
    from app.services.calculators.estimate_reference import (
        _electrical_alternative, matches_saved_basis, regional_snapshot, review_supplement,
    )

    snapshot = spec.get("public_price_reference")
    if (snapshot is None or spec.get("engineer_overrides")
            or ("preliminary_basis" in spec and not matches_saved_basis(spec["preliminary_basis"]))
            or spec.get("regional_cost_reference") != regional_snapshot()):
        return None
    rates = public_rates(snapshot)
    matches = {}
    steel: dict[str, dict[str, float]] = {}
    for row in pending:
        key = row["ref"]
        if not key or row["amount"] is not None or row["status"] != "UNPRICED":
            continue
        source = by_id.get(key, {})
        held = holds.get(key, {})
        codes = comparable_codes(row, source)
        if source.get("kind") == "pump":
            candidate = _electrical_alternative(held, source, spec, calc, public_pump=True)
            if candidate:
                codes = [candidate[0]]
        if source.get("kind") == "wall_head_joint" and review_supplement(held, source, spec, calc, None):
            codes = ["RMUTT-PU"]
        if codes:
            matches[key] = codes
            # Only the validated civil rebar match has the same grade and diameter and a
            # defined tonne-to-kg conversion. Do not extend prices for partial alternatives.
            if (key.startswith("boq.civil_v2.rebar.") and row["unit"] == "kg" and len(codes) == 1
                    and rates[codes[0]]["unit"] == "ตัน" and rates[codes[0]]["basis"] == "MATERIAL_AND_LABOR"):
                per_kg = Decimal(str(rates[codes[0]]["price"])) / 1000
                amount = (per_kg * Decimal(str(row["quantity"]))).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
                steel[key] = {"per_kg_thb": float(per_kg), "comparison_thb": float(amount)}
    steel_total = sum(Decimal(str(item["comparison_thb"])) for item in steel.values())
    return {"version": snapshot["version"], "origin": snapshot["origin"], "status": "REFERENCE_ONLY",
            "rates": rates, "matches": matches, "rebar": steel,
            "rebar_comparison_thb": float(steel_total) if steel else None}
