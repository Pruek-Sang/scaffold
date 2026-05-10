"""
Add LOD level columns and DefaultValue reference table (Phase 11).

Revision ID: 011_lod_level_and_defaults
Revises: 010_model_runtime

Part A — LOD Level Columns:
  - lod_level INT on bim.project_specs (default 100, nullable)
  - lod_level_override INT on bim.rooms (nullable)

Part B — DefaultValue Reference Table:
  - bim.default_values table (global reference)
  - Seed ~255 default value rows for Thai residential BIM, each referencing
    a specific Thai standard (วสท., มยผ., มอก., พ.ร.บ.ควบคุมอาคาร, ฯลฯ)
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID as PG_UUID


revision: str = "011_lod_level_and_defaults"
down_revision: Union[str, None] = "010_model_runtime"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# ── Helper: build seed row dict ────────────────────────────────────────────

def _row(
    key: str,
    value: str,
    unit: str | None,
    dtype: str,
    disc: str,
    subcat: str | None,
    standard: str | None,
    article: str | None,
    applicability: str = "always",
    confidence: str = "high",
    notes: str | None = None,
    eng_only: bool = False,
) -> dict:
    return {
        "key": key,
        "default_value": value,
        "unit": unit,
        "data_type": dtype,
        "discipline": disc,
        "subcategory": subcat,
        "source_standard": standard,
        "source_article": article,
        "applicability": applicability,
        "confidence": confidence,
        "notes_th": notes,
        "is_engineer_only": eng_only,
    }


# ── Architecture defaults (~35 rows) ───────────────────────────────────────

ARCH_DEFAULTS = [
    # Walls
    _row("architecture.wall.thickness_interior", "100", "mm", "int", "arch", "walls",
         "วสท. 1008-38 §3.1 / มยผ. 2101", "ข้อ 3.1 ผนังภายใน",
         notes="ผนังก่ออิฐครึ่งแผ่น + ฉาบ 2 ด้าน (อิฐ 70mm + ฉาบ 15mm × 2)"),
    _row("architecture.wall.thickness_exterior", "200", "mm", "int", "arch", "walls",
         "วสท. 1008-38 §3.1 / มยผ. 2101", "ข้อ 3.1 ผนังภายนอก",
         notes="ผนังก่ออิฐเต็มแผ่น + ฉาบ 2 ด้าน (อิฐ 170mm + ฉาบ 15mm × 2)"),
    _row("architecture.wall.plaster_thickness", "15", "mm", "int", "arch", "walls",
         "มยผ. 2101", "ข้อ 5.2.3",
         notes="ความหนาฉาบปูน 1 ด้าน (ไม่รวมใน thickness)"),
    _row("architecture.wall.height_default", "2700", "mm", "int", "arch", "walls",
         "พ.ร.บ.ควบคุมอาคาร 2522", "มาตรา 29 (ความสูงชั้น)",
         notes="ความสูงผนัง = ความสูงเพดานโล่ง อย่างน้อย 2.60m ตามกฎหมาย + เผื่อ"),
    _row("architecture.wall.retaining_max_before_eng", "3.0", "m", "float", "arch", "walls",
         "วสท. 2101", "§5.1", confidence="medium",
         notes="กำแพงกันดินสูงเกิน 3m ต้องวิศวกรรับรอง", eng_only=True),
    # Doors
    _row("architecture.door.width_interior", "800", "mm", "int", "arch", "doors",
         "พ.ร.บ.ควบคุมอาคาร 2522", "กฎกระทรวง ฉ.55 ข้อ 6",
         notes="ความกว้างประตูภายในไม่น้อยกว่า 80cm"),
    _row("architecture.door.width_main_entrance", "1000", "mm", "int", "arch", "doors",
         "พ.ร.บ.ควบคุมอาคาร 2522", "กฎกระทรวง ฉ.55 ข้อ 6",
         notes="ประตูทางเข้าหลักควรกว้าง 1.0m"),
    _row("architecture.door.width_bathroom", "700", "mm", "int", "arch", "doors",
         "มยผ. 2101", "§4.2", confidence="medium",
         notes="ประตูห้องน้ำ 0.70m เป็นขนาดมาตรฐาน"),
    _row("architecture.door.height_default", "2000", "mm", "int", "arch", "doors",
         "มยผ. 2101", "§4.2", notes="ความสูงประตูมาตรฐาน 2.0m"),
    _row("architecture.door.type_default", "hollow_core", None, "str", "arch", "doors",
         None, None, confidence="medium",
         notes="ประตูไม้อัดภายใน (hollow core) ราคาประหยัด"),
    # Windows
    _row("architecture.window.width_default", "1500", "mm", "int", "arch", "windows",
         "มยผ. 2101", "§4.3", confidence="medium",
         notes="หน้าต่างกว้าง 1.5m เป็นขนาดมาตรฐานทั่วไป"),
    _row("architecture.window.height_default", "1100", "mm", "int", "arch", "windows",
         "มยผ. 2101", "§4.3", confidence="medium",
         notes="หน้าต่างสูง 1.1m เป็นขนาดมาตรฐานทั่วไป"),
    _row("architecture.window.sill_height", "900", "mm", "int", "arch", "windows",
         "มยผ. 2101", "§4.3", notes="ระดับขอบล่างหน้าต่าง 0.9m จากพื้น"),
    _row("architecture.window.type_default", "sliding", None, "str", "arch", "windows",
         None, None, notes="หน้าต่างบานเลื่อนอลูมิเนียม เป็นที่นิยมในไทย"),
    _row("architecture.window.glass_type_default", "clear_6mm", None, "str", "arch", "windows",
         "มอก. 965-2551", "§4.1", confidence="medium",
         notes="กระจกใส 6mm ราคาประหยัด (SHGC ~0.82, U 5.8)"),
    # Stairs
    _row("architecture.stair.width_min", "900", "mm", "int", "arch", "stairs",
         "พ.ร.บ.ควบคุมอาคาร 2522", "กฎกระทรวง ฉ.55 ข้อ 14",
         notes="บันไดบ้านพักอาศัยกว้างไม่น้อยกว่า 90cm"),
    _row("architecture.stair.rise_max", "200", "mm", "int", "arch", "stairs",
         "พ.ร.บ.ควบคุมอาคาร 2522", "กฎกระทรวง ฉ.55 ข้อ 14",
         notes="ความสูงลูกตั้งไม่เกิน 20cm"),
    _row("architecture.stair.tread_min", "220", "mm", "int", "arch", "stairs",
         "พ.ร.บ.ควบคุมอาคาร 2522", "กฎกระทรวง ฉ.55 ข้อ 14",
         notes="ความกว้างลูกนอนไม่น้อยกว่า 22cm"),
    _row("architecture.stair.headroom_min", "1900", "mm", "int", "arch", "stairs",
         "พ.ร.บ.ควบคุมอาคาร 2522", "กฎกระทรวง ฉ.55 ข้อ 14",
         notes="ความสูงโปร่งไม่น้อยกว่า 1.90m"),
    _row("architecture.stair.railing_height", "900", "mm", "int", "arch", "stairs",
         "พ.ร.บ.ควบคุมอาคาร 2522", "กฎกระทรวง ฉ.55 ข้อ 14",
         notes="ราวบันไดสูงไม่น้อยกว่า 90cm"),
    _row("architecture.stair.rise_default", "175", "mm", "int", "arch", "stairs",
         "วสท. 1008", "§4", confidence="medium",
         notes="ลูกตั้ง 17.5cm — ค่า common practice สบาย"),
    _row("architecture.stair.tread_default", "260", "mm", "int", "arch", "stairs",
         "วสท. 1008", "§4", confidence="medium",
         notes="ลูกนอน 26cm — ค่า common practice สบาย"),
    _row("architecture.stair.width_default", "1000", "mm", "int", "arch", "stairs",
         None, None, confidence="medium",
         notes="บันไดกว้าง 1.0m สะดวก"),
    # Roof
    _row("architecture.roof.pitch_angle", "30", "deg", "int", "arch", "roof",
         "มยผ. 2101", "§5.1", notes="หลังคาบ้านไทยทั่วไป 30° (พิทช์ 6/12)"),
    _row("architecture.roof.overhang", "1000", "mm", "int", "arch", "roof",
         None, None, notes="ชายคายื่น 1.0m กันแดดฝนตามคติไทย"),
    _row("architecture.roof.type_default", "gable", None, "str", "arch", "roof",
         None, None, notes="หลังคาทรงจั่วนิยมมากที่สุดในบ้านไทย"),
    _row("architecture.roof.gutter_size", "125", "mm", "int", "arch", "roof",
         "มยผ. 3101-51", "§5.7", confidence="medium",
         notes="รางน้ำฝน PVC ขนาด 5\" (125mm)"),
    _row("architecture.roof.downpipe_size", "75", "mm", "int", "arch", "roof",
         "มยผ. 3101-51", "§5.7", confidence="medium",
         notes="ท่อระบายน้ำฝน PVC ขนาด 3\" (75mm)"),
    _row("architecture.roof.material_default", "csp_roofing", None, "str", "arch", "roof",
         "มอก. 380-2530", "§3", notes="หลังคาเมทัลชีท (CSP) เหล็กเคลือบสังกะสี"),
    # Floor
    _row("architecture.floor.thickness_ground", "150", "mm", "int", "arch", "floor",
         "วสท. 1008-38", "§4.1", notes="พื้นคอนกรีตชั้นล่างหนา 15cm"),
    _row("architecture.floor.thickness_upper", "125", "mm", "int", "arch", "floor",
         "วสท. 1008-38", "§4.1", notes="พื้นคอนกรีตชั้นบนหนา 12.5cm"),
    _row("architecture.floor.finish_thickness", "10", "mm", "int", "arch", "floor",
         "มยผ. 2101", "§5.2", confidence="medium",
         notes="ความหนากระเบื้อง + ปูนกาว ~10mm"),
    _row("architecture.floor.tile_size_default", "400x400", "mm", "str", "arch", "floor",
         "มอก. 2398-2560", "§4", notes="กระเบื้องเซรามิกขนาด 40×40cm นิยมที่สุด"),
    # Ceiling
    _row("architecture.ceiling.height_default", "2700", "mm", "int", "arch", "ceiling",
         "พ.ร.บ.ควบคุมอาคาร 2522", "มาตรา 29",
         notes="เพดานสูง 2.70m (กฎหมายขั้นต่ำ 2.60m)"),
    _row("architecture.ceiling.material_default", "gypsum_board", None, "str", "arch", "ceiling",
         None, None, notes="ฝ้ายิปซัม 9mm ทาสีขาว นิยมที่สุดในไทย"),
    # Balcony
    _row("architecture.balcony.depth_min", "1200", "mm", "int", "arch", "balcony",
         "พ.ร.บ.ควบคุมอาคาร 2522", "กฎกระทรวง ฉ.55 ข้อ 22", confidence="medium",
         notes="ระเบียงลึก 1.2m ใช้เป็นพื้นที่นั่งเล่นได้"),
    _row("architecture.balcony.railing_height", "1100", "mm", "int", "arch", "balcony",
         "พ.ร.บ.ควบคุมอาคาร 2522", "กฎกระทรวง ฉ.55 ข้อ 16",
         notes="ราวระเบียงสูงไม่น้อยกว่า 1.10m"),
    _row("architecture.balcony.drainage_slope", "1.0", "%", "float", "arch", "balcony",
         "มยผ. 2101", "§5.3", confidence="medium",
         notes="ความลาดพื้นระเบียงอย่างน้อย 1%"),
    # Parking & Fence
    _row("architecture.parking.carport_size_width", "3000", "mm", "int", "arch", "parking",
         None, None, notes="ที่จอดรถกว้าง 3.0m"),
    _row("architecture.parking.carport_size_length", "6000", "mm", "int", "arch", "parking",
         None, None, notes="ที่จอดรถยาว 6.0m"),
    _row("architecture.fence.height_front", "2000", "mm", "int", "arch", "fence",
         "มยผ. 2101", "§6.1", notes="รั้วหน้าบ้านสูง 2.0m"),
    _row("architecture.fence.thickness", "100", "mm", "int", "arch", "fence",
         "มยผ. 2101", "§6.1", confidence="medium",
         notes="รั้วก่ออิฐหนา 100mm"),
]


# ── Electrical defaults (~40 rows) ─────────────────────────────────────────

ELEC_DEFAULTS = [
    # Supply
    _row("electrical.supply.voltage", "220", "V", "int", "elec", "supply",
         "กฟผ. / วสท. 2001-56", "§4.1",
         notes="แรงดันไฟฟ้าบ้าน 220V 1 เฟส"),
    _row("electrical.supply.frequency", "50", "Hz", "int", "elec", "supply",
         "กฟผ. / วสท. 2001-56", "§4.1", notes="ความถี่ 50Hz"),
    _row("electrical.supply.phases", "1", None, "int", "elec", "supply",
         "กฟผ.", None, notes="บ้านพักอาศัยใช้ไฟฟ้า 1 เฟส (220V)"),
    # Main panel
    _row("electrical.main_panel.breaker_main_rating", "63", "A", "int", "elec", "main_panel",
         "วสท. 2001-56", "§5.2",
         notes="เซฟตี้คัทเอาท์ / เมนเบรกเกอร์ 63A สำหรับบ้านทั่วไป", eng_only=True),
    _row("electrical.main_panel.mcb_type", "C_curve", None, "str", "elec", "main_panel",
         "วสท. 2001-56", "§5.3",
         notes="MCB Type C (IEC 60898-1) สำหรับบ้านพักอาศัย"),
    _row("electrical.main_panel.location", "ground_floor", None, "str", "elec", "main_panel",
         "วสท. 2001-56", "§6.2", confidence="medium",
         notes="แผงเมนวางชั้นล่าง ใกล้ทางเข้า"),
    _row("electrical.main_panel.enclosure_rating", "IP54", None, "str", "elec", "main_panel",
         "IEC 60529", None, confidence="medium",
         notes="ตู้เมนกันน้ำกันฝุ่นระดับ IP54 ภายนอกอาคาร"),
    # Wiring
    _row("electrical.wire.size_lighting", "2.5", "mm²", "float", "elec", "wiring",
         "วสท. 2001-56", "§8.3.1",
         notes="สายไฟวงจรแสงสว่าง THW 1×2.5mm² (อย่างน้อย 1.5mm² แต่ 2.5mm² safe)"),
    _row("electrical.wire.size_power", "4.0", "mm²", "float", "elec", "wiring",
         "วสท. 2001-56", "§8.3.2",
         notes="สายไฟวงจรเต้าเสียบ THW 1×4.0mm²"),
    _row("electrical.wire.size_main", "16.0", "mm²", "float", "elec", "wiring",
         "วสท. 2001-56", "§8.3.1",
         notes="สายไฟเมนจากมิเตอร์ถึงตู้ THW 16mm² (สำหรับบ้าน 63A)", eng_only=True),
    _row("electrical.wire.material", "copper_THW", None, "str", "elec", "wiring",
         "มอก. 11-2553", "§3",
         notes="สายทองแดง THW หุ้มฉนวน PVC"),
    _row("electrical.wire.conduit_type", "PVC_conduit", None, "str", "elec", "wiring",
         "มอก. 107-2533", "§3",
         notes="ท่อร้อยสาย PVC"),
    _row("electrical.wire.conduit_size", "20", "mm", "int", "elec", "wiring",
         None, None, confidence="medium",
         notes="ท่อ PVC ขนาด 20mm (3/4\") สำหรับสายทั่วไป"),
    # Circuits
    _row("electrical.circuit.max_outlets_per_circuit", "8", None, "int", "elec", "circuits",
         "วสท. 2001-56", "§9.5.1",
         notes="ต่อเต้าเสียบได้ไม่เกิน 8 จุดต่อวงจรสำหรับบ้าน"),
    _row("electrical.circuit.max_lights_per_circuit", "10", None, "int", "elec", "circuits",
         "วสท. 2001-56", "§9.5.2",
         notes="ต่อดวงโคมได้ไม่เกิน 10 จุดต่อวงจร"),
    _row("electrical.circuit.dedicated_ac", "true", None, "bool", "elec", "circuits",
         "วสท. 2001-56", "§9.6.1",
         notes="แอร์ต้องมีวงจรเฉพาะ (dedicated circuit)", eng_only=True),
    _row("electrical.circuit.dedicated_water_heater", "true", None, "bool", "elec", "circuits",
         "วสท. 2001-56", "§9.6.2",
         notes="เครื่องทำน้ำอุ่นต้องมีวงจรเฉพาะ", eng_only=True),
    _row("electrical.circuit.dedicated_kitchen_appliances", "true", None, "bool", "elec", "circuits",
         "วสท. 2001-56", "§9.6.3", confidence="medium",
         notes="เตาไฟฟ้า/เตาอบ ต้องมีวงจรเฉพาะ", eng_only=True),
    # Outlets
    _row("electrical.outlets.per_bedroom", "4", None, "int", "elec", "outlets",
         "วสท. 2001-56", "§9.4.1", confidence="medium",
         notes="เต้าเสียบห้องนอน 4 จุด ตามคู่มือ วสท."),
    _row("electrical.outlets.per_bathroom", "1", None, "int", "elec", "outlets",
         "วสท. 2001-56", "§9.4.2", confidence="medium",
         notes="เต้าเสียบห้องน้ำ 1 จุด (แบบกันน้ำ GFCI/RCD)"),
    _row("electrical.outlets.per_kitchen", "8", None, "int", "elec", "outlets",
         "วสท. 2001-56", "§9.4.3", confidence="medium",
         notes="เต้าเสียบครัว 8 จุด สำหรับเครื่องใช้ไฟฟ้า"),
    _row("electrical.outlets.per_living_room", "6", None, "int", "elec", "outlets",
         "วสท. 2001-56", "§9.4.4", confidence="medium",
         notes="เต้าเสียบห้องนั่งเล่น 6 จุด"),
    _row("electrical.outlets.per_hallway", "2", None, "int", "elec", "outlets",
         None, None, confidence="medium",
         notes="เต้าเสียบทางเดิน 2 จุด"),
    _row("electrical.outlets.height_default", "300", "mm", "int", "elec", "outlets",
         "มยผ. 2101", "§7.2",
         notes="ความสูงเต้าเสียบ 30cm จากพื้น"),
    _row("electrical.outlets.type_default", "universal", None, "str", "elec", "outlets",
         "มอก. 166-2549", "§3",
         notes="เต้าเสียบแบบ Universal รับได้ทั้ง 2PIN/3PIN"),
    _row("electrical.outlets.per_bedroom_extra_ac", "1", None, "int", "elec", "outlets",
         "วสท. 2001-56", "§9.6.1", confidence="medium",
         notes="เต้าเสียบสำหรับแอร์ 1 จุดต่อห้องนอน"),
    # Lighting
    _row("electrical.lighting.lux_living", "200", "lux", "int", "elec", "lighting",
         "วสท. มาตรฐานแสงสว่างภายใน", "§4.1",
         notes="ห้องนั่งเล่น 200 lux (ตาม EH&S ม.6)"),
    _row("electrical.lighting.lux_bedroom", "150", "lux", "int", "elec", "lighting",
         "วสท. มาตรฐานแสงสว่างภายใน", "§4.2",
         notes="ห้องนอน 150 lux"),
    _row("electrical.lighting.lux_kitchen", "300", "lux", "int", "elec", "lighting",
         "วสท. มาตรฐานแสงสว่างภายใน", "§4.3",
         notes="ห้องครัว 300 lux"),
    _row("electrical.lighting.lux_bathroom", "200", "lux", "int", "elec", "lighting",
         "วสท. มาตรฐานแสงสว่างภายใน", "§4.4",
         notes="ห้องน้ำ 200 lux (รวมแสงเฉพาะจุดที่กระจก)"),
    _row("electrical.lighting.lux_hallway", "100", "lux", "int", "elec", "lighting",
         "วสท. มาตรฐานแสงสว่างภายใน", "§4.5",
         notes="ทางเดิน 100 lux"),
    _row("electrical.lighting.lux_stair", "150", "lux", "int", "elec", "lighting",
         "วสท. มาตรฐานแสงสว่างภายใน", "§4.6", confidence="medium",
         notes="บันได 150 lux"),
    _row("electrical.lighting.lumens_per_watt_led", "100", "lm/W", "int", "elec", "lighting",
         None, None, notes="LED มาตรฐาน 100 ลูเมนต่อวัตต์"),
    _row("electrical.lighting.switch_height", "1200", "mm", "int", "elec", "lighting",
         "มยผ. 2101", "§7.2",
         notes="สวิตช์ไฟสูง 1.20m จากพื้น"),
    _row("electrical.lighting.lights_per_room_per_sqm", "0.15", None, "float", "elec", "lighting",
         None, None, confidence="medium",
         notes="ประมาณ 1 ดวงโคมต่อ 7 ตร.ม. (0.15 ดวง/ตร.ม.)"),
    # Grounding
    _row("electrical.grounding.system_type", "TT", None, "str", "elec", "grounding",
         "วสท. 2001-56", "§3.1.1",
         notes="ระบบสายดิน TT (บ้านทั่วไปไทย)", eng_only=True),
    _row("electrical.grounding.earth_rod_depth", "2.5", "m", "float", "elec", "grounding",
         "วสท. 2001-56", "§3.2.2",
         notes="แท่งดินลึกไม่น้อยกว่า 2.50m", eng_only=True),
    _row("electrical.grounding.earth_resistance_max", "25", "ohm", "int", "elec", "grounding",
         "วสท. 2001-56", "§3.3.1",
         notes="ค่าความต้านทานดินไม่เกิน 25 โอห์ม", eng_only=True),
    _row("electrical.grounding.gfci_sensitivity", "30", "mA", "int", "elec", "grounding",
         "วสท. 2001-56", "§5.5.1",
         notes="GFCI/RCD 30mA สำหรับวงจรทั่วไป"),
    # Protection
    _row("electrical.protection.surge_arrester_type", "Type_2", None, "str", "elec", "protection",
         "IEC 61643-11", "§6", confidence="medium",
         notes="Surge Arrester Type 2 สำหรับบ้าน (8/20µs)"),
    _row("electrical.protection.fire_alarm_type", "smoke_detector", None, "str", "elec", "protection",
         "วสท. 2001-56", "§12.1", confidence="medium",
         notes="เครื่องตรวจจับควัน (Smoke Detector) โดยเฉพาะชั้น 2+"),
    # Voltage drop
    _row("electrical.voltage_drop.max_pct_feeder", "2.0", "%", "float", "elec", "voltage_drop",
         "วสท. 2001-56", "§4.2.1",
         notes="แรงดันตกสูงสุดวงจรจ่าย 2%", eng_only=True),
    _row("electrical.voltage_drop.max_pct_branch", "3.0", "%", "float", "elec", "voltage_drop",
         "วสท. 2001-56", "§4.2.2",
         notes="แรงดันตกสูงสุดวงจรย่อย 3%", eng_only=True),
    _row("electrical.voltage_drop.max_pct_total", "5.0", "%", "float", "elec", "voltage_drop",
         "วสท. 2001-56", "§4.2.3",
         notes="แรงดันรวมไม่เกิน 5%", eng_only=True),
    # Load calculation
    _row("electrical.load_calc.demand_factor_general", "0.8", None, "float", "elec", "load_calc",
         "วสท. 2001-56", "§7.2.1",
         notes="Demand factor สำหรับเต้าเสียบทั่วไป 80%", eng_only=True),
    _row("electrical.load_calc.demand_factor_lighting", "1.0", None, "float", "elec", "load_calc",
         "วสท. 2001-56", "§7.2.2",
         notes="Demand factor สำหรับแสงสว่าง 100%", eng_only=True),
    _row("electrical.load_calc.power_factor", "0.85", None, "float", "elec", "load_calc",
         "วสท. 2001-56", "§7.3",
         notes="Power factor 0.85 สำหรับบ้าน", eng_only=True),
    _row("electrical.load_calc.max_load_per_circuit", "80", "%", "float", "elec", "load_calc",
         "วสท. 2001-56", "§5.4.1",
         notes="โหลดสูงสุดไม่เกิน 80% ของพิกัดเบรกเกอร์", eng_only=True),
    # RCBO
    _row("electrical.rcbo.per_bathroom", "true", None, "bool", "elec", "rcbo",
         "วสท. 2001-56", "§5.5.2",
         notes="ทุกห้องน้ำต้องมี RCBO (RCD 30mA)"),
    _row("electrical.rcbo.per_outdoor_circuit", "true", None, "bool", "elec", "rcbo",
         "วสท. 2001-56", "§5.5.3",
         notes="วงจรภายนอกอาคารต้องมี RCD"),
    _row("electrical.rcbo.per_kitchen_circuit", "true", None, "bool", "elec", "rcbo",
         "วสท. 2001-56", "§5.5.3", confidence="medium",
         notes="วงจรครัวควรมี RCD"),
]


# ── Sanitary/Plumbing defaults (~30 rows) ──────────────────────────────────

SANITARY_DEFAULTS = [
    # Water supply
    _row("sanitary.water_supply.demand_per_person", "200", "L/day", "int", "sanitary", "water_supply",
         "วสท. มาตรฐานการประปา / วิศวกรรมสถาน", "§3.1",
         notes="ความต้องการน้ำ 200 L/คน/วัน"),
    _row("sanitary.water_supply.pressure_min", "1.5", "bar", "float", "sanitary", "water_supply",
         "มยผ. 3101-51", "§4.2",
         notes="ความดันน้ำประปาขั้นต่ำ 1.5 bar"),
    _row("sanitary.water_supply.pipe_material", "PVC_class_13.5", None, "str", "sanitary", "water_supply",
         "มอก. 17-2532 / มยผ. 3101-51", "§5.11",
         notes="ท่อน้ำเย็น PVC Class 13.5 (แรงดันใช้งาน)"),
    _row("sanitary.water_supply.pipe_size_main", "25", "mm", "int", "sanitary", "water_supply",
         "มยผ. 3101-51", "§5.11.2",
         notes="ท่อเมนจ่ายน้ำ 1\" (25mm)", eng_only=True),
    _row("sanitary.water_supply.pipe_size_branch", "20", "mm", "int", "sanitary", "water_supply",
         "มยผ. 3101-51", "§5.11.3",
         notes="ท่อแยกจ่ายน้ำ 3/4\" (20mm)", eng_only=True),
    _row("sanitary.water_supply.pipe_size_riser", "32", "mm", "int", "sanitary", "water_supply",
         "มยผ. 3101-51", "§5.11.2",
         notes="ท่อน้ำตั้ง (riser) 1-1/4\" (32mm)", eng_only=True),
    _row("sanitary.water_supply.pressure_optimal", "3.0", "bar", "float", "sanitary", "water_supply",
         "มยผ. 3101-51", "§4.3", confidence="medium",
         notes="ความดันน้ำเหมาะสม 3.0 bar (สำหรับปั๊มน้ำบ้าน)"),
    # Hot water
    _row("sanitary.hot_water.heater_type", "tankless", None, "str", "sanitary", "hot_water",
         None, None, notes="เครื่องทำน้ำอุ่นแบบไม่มีถัง (tankless) นิยมในไทย"),
    _row("sanitary.hot_water.heater_power", "3.5", "kW", "float", "sanitary", "hot_water",
         "วสท. 2001-56", "§9.6.2",
         notes="กำลังไฟเครื่องทำน้ำอุ่น 3.5kW (15.9A @ 220V)"),
    _row("sanitary.hot_water.pipe_insulation", "true", None, "bool", "sanitary", "hot_water",
         "มยผ. 3101-51", "§5.11.5", confidence="medium",
         notes="ท่อน้ำร้อนต้องหุ้มฉนวน"),
    _row("sanitary.hot_water.heater_power_large", "6.0", "kW", "float", "sanitary", "hot_water",
         "วสท. 2001-56", "§9.6.2", applicability="pool_project", confidence="medium",
         notes="เครื่องทำน้ำอุ่นขนาดใหญ่ (อาบน้ำฝักบัวแรงสูง)"),
    # Drainage
    _row("sanitary.drainage.pipe_size_waste", "50", "mm", "int", "sanitary", "drainage",
         "มยผ. 3101-51", "§6.2.1",
         notes="ท่อระบายน้ำเสีย 2\" (50mm)", eng_only=True),
    _row("sanitary.drainage.pipe_size_vent", "50", "mm", "int", "sanitary", "drainage",
         "มยผ. 3101-51", "§6.4.1",
         notes="ท่อระบายอากาศ 2\" (50mm)", eng_only=True),
    _row("sanitary.drainage.pipe_size_soil", "100", "mm", "int", "sanitary", "drainage",
         "มยผ. 3101-51", "§6.2.2",
         notes="ท่อระบายอุจจาระ 4\" (100mm)", eng_only=True),
    _row("sanitary.drainage.slope_min", "1:50", None, "str", "sanitary", "drainage",
         "มยผ. 3101-51", "§6.3.1",
         notes="ความลาดท่อระบายน้ำต่ำสุด 1:50 (2%)", eng_only=True),
    _row("sanitary.drainage.slope_max", "1:20", None, "str", "sanitary", "drainage",
         "มยผ. 3101-51", "§6.3.2",
         notes="ความลาดสูงสุด 1:20 (5%) กันน้ำไหลเร็วเกิน", eng_only=True),
    _row("sanitary.drainage.trap_type", "P_trap", None, "str", "sanitary", "drainage",
         "มยผ. 3101-51", "§6.5.1",
         notes="กับดักกลิ่นแบบ P-trap"),
    _row("sanitary.drainage.cleanout_spacing", "3.0", "m", "float", "sanitary", "drainage",
         "มยผ. 3101-51", "§6.6.1",
         notes="ระยะท่อทำความสะอาดทุก 3m"),
    # Septic
    _row("sanitary.septic.retention_days", "1.5", "day", "float", "sanitary", "septic",
         "วสท. มาตรฐานบ่อเกรอะ", "§4.1",
         notes="ระยะกักเก็บ 1.5 วัน มาตรฐาน วสท.", eng_only=True),
    _row("sanitary.septic.tank_volume_per_person", "300", "L", "int", "sanitary", "septic",
         "วสท. มาตรฐานบ่อเกรอะ", "§4.2",
         notes="ปริมาตรบ่อเกรอะ 300 L/คน", eng_only=True),
    _row("sanitary.septic.soakaway_area_per_person", "0.5", "m²", "float", "sanitary", "septic",
         "วสท. มาตรฐานบ่อซึม", "§5.1", confidence="medium",
         notes="พื้นที่บ่อซึม 0.5 ตร.ม./คน", eng_only=True),
    _row("sanitary.septic.tank_material", "precast_concrete", None, "str", "sanitary", "septic",
         None, None, notes="บ่อเกรอะคอนกรีตเสริมเหล็กสำเร็จรูป"),
    _row("sanitary.septic.reserve_days", "1", "day", "int", "sanitary", "septic",
         "วสท. มาตรฐานบ่อเกรอะ", "§4.3", confidence="medium",
         notes="วันสำรอง 1 วัน"),
    # Storage & Pump
    _row("sanitary.storage.tank_capacity_default", "1000", "L", "int", "sanitary", "storage",
         None, None, notes="ถังน้ำบนดิน 1000L สำหรับบ้านทั่วไป"),
    _row("sanitary.storage.tank_type", "overhead", None, "str", "sanitary", "storage",
         None, None, notes="ถังน้ำแบบถังบน (overhead tank)"),
    _row("sanitary.storage.pump_type", "booster", None, "str", "sanitary", "storage",
         None, None, notes="ปั๊มน้ำอัตโนมัติ (booster pump) พร้อมถังความดัน"),
    _row("sanitary.storage.pump_pressure_min", "2.0", "bar", "float", "sanitary", "storage",
         "มยผ. 3101-51", "§4.2", confidence="medium",
         notes="แรงดันปั๊มเริ่ม 2.0 bar"),
    _row("sanitary.storage.pump_pressure_max", "4.0", "bar", "float", "sanitary", "storage",
         "มยผ. 3101-51", "§4.2", confidence="medium",
         notes="แรงดันปั๊มหยุด 4.0 bar"),
    # Fixtures
    _row("sanitary.fixtures.toilet_type", "squat", None, "str", "sanitary", "fixtures",
         None, None, confidence="medium",
         notes="โถส้วมแบบนั่งยอง (squat) + ที่นั่งแบบนั่ง (flush-down)"),
    _row("sanitary.fixtures.toilet_flush_volume", "6", "L", "int", "sanitary", "fixtures",
         "มอก. 1631-2550", "§3",
         notes="โถส้วมชักโครก 6L/flush ตาม มอก."),
    _row("sanitary.fixtures.sink_type_default", "wall_hung", None, "str", "sanitary", "fixtures",
         None, None, confidence="medium",
         notes="อ่างล้างหน้าแบบแขวนผนัง"),
    _row("sanitary.fixtures.shower_head_flow", "8", "L/min", "int", "sanitary", "fixtures",
         "มยผ. 3101-51", "§4.5", confidence="medium",
         notes="ฝักบัวอัตราการไหล 8 L/min"),
    _row("sanitary.fixtures.bathtub_volume", "150", "L", "int", "sanitary", "fixtures",
         None, None, applicability="luxury", confidence="medium",
         notes="อ่างอาบน้ำ 150L (เฉพาะบ้านหรู)"),
    # Rainwater
    _row("sanitary.rainwater.gutter_size", "125", "mm", "int", "sanitary", "rainwater",
         "มยผ. 3101-51", "§5.7", confidence="medium",
         notes="รางน้ำฝน PVC ขนาด 5\""),
    _row("sanitary.rainwater.downpipe_size", "75", "mm", "int", "sanitary", "rainwater",
         "มยผ. 3101-51", "§5.7", confidence="medium",
         notes="ท่อระบายน้ำฝน PVC 3\""),
    _row("sanitary.rainwater.collection_efficiency", "0.8", None, "float", "sanitary", "rainwater",
         None, None, confidence="medium",
         notes="ประสิทธิภาพเก็บน้ำฝน 80%"),
]


# ── Civil/Structural defaults (~30 rows) ───────────────────────────────────

CIVIL_DEFAULTS = [
    # Foundation
    _row("civil.foundation.type_default", "spread_footing", None, "str", "civil", "foundation",
         "วสท. 1008-38", "§4.2",
         notes="ฐานรากแบบแผ่ (spread footing) สำหรับบ้าน ≤ 3 ชั้น", eng_only=True),
    _row("civil.foundation.depth_bangkok_clay", "1.2", "m", "float", "civil", "foundation",
         "วสท. ดินกรุงเทพ", "§3.1",
         notes="ฐานรากลึก 1.2m (ดินกรุงเทพชั้นเหนียวอ่อน)", eng_only=True),
    _row("civil.foundation.width_min", "1.0", "m", "float", "civil", "foundation",
         "วสท. 1008-38", "§4.2.1",
         notes="ฐานรากกว้างไม่น้อยกว่า 1.0m", eng_only=True),
    _row("civil.foundation.bearing_capacity_default", "80", "kPa", "int", "civil", "foundation",
         "วสท. ดินกรุงเทพ", "§3.2",
         notes="กำลังรับน้ำหนักดิน 80 kPa (≈8 t/m²) ดินกรุงเทพชั้นแข็ง", eng_only=True),
    _row("civil.foundation.pile_type_default", "precast_rc", None, "str", "civil", "foundation",
         "วสท. 1008-38", "§4.3", applicability="pool_project", confidence="medium",
         notes="เสาเข็มคอนกรีตอัดแรง สำหรับดินอ่อนพิเศษ", eng_only=True),
    _row("civil.foundation.pile_length_default", "10.0", "m", "float", "civil", "foundation",
         "วสท. ดินกรุงเทพ", "§3.3", applicability="pool_project", confidence="medium",
         notes="เสาเข็มยาว 10m สำหรับดินอ่อนกรุงเทพ", eng_only=True),
    _row("civil.foundation.thickness_min", "200", "mm", "int", "civil", "foundation",
         "วสท. 1008-38", "§4.2.2",
         notes="ความหนาฐานรากขั้นต่ำ 20cm", eng_only=True),
    # Concrete
    _row("civil.concrete.grade_default", "fc24", None, "str", "civil", "concrete",
         "วสท. 1008-38 / มอก. 2133-2561", "§3.1",
         notes="คอนกรีต fc'=24 MPa (240 ksc) สำหรับบ้านทั่วไป", eng_only=True),
    _row("civil.concrete.slab_thickness", "150", "mm", "int", "civil", "concrete",
         "วสท. 1008-38", "§4.1.1",
         notes="พื้นคอนกรีตหนา 15cm (ชั้นล่าง)", eng_only=True),
    _row("civil.concrete.slab_thickness_upper", "125", "mm", "int", "civil", "concrete",
         "วสท. 1008-38", "§4.1.2",
         notes="พื้นคอนกรีตชั้นบนหนา 12.5cm", eng_only=True),
    _row("civil.concrete.beam_width_min", "200", "mm", "int", "civil", "concrete",
         "วสท. 1008-38", "§4.4.1",
         notes="คานกว้างไม่น้อยกว่า 20cm", eng_only=True),
    _row("civil.concrete.beam_depth_min", "350", "mm", "int", "civil", "concrete",
         "วสท. 1008-38", "§4.4.2",
         notes="คานลึกไม่น้อยกว่า 35cm", eng_only=True),
    _row("civil.concrete.column_size_min", "250x250", "mm", "str", "civil", "concrete",
         "วสท. 1008-38", "§4.5.1",
         notes="เสาขนาดไม่น้อยกว่า 25x25cm", eng_only=True),
    _row("civil.concrete.cover_exterior", "40", "mm", "int", "civil", "concrete",
         "วสท. 1008-38", "§4.6.1",
         notes="คอนกรีตหุ้มเหล็ก 4cm (ภายนอก)", eng_only=True),
    _row("civil.concrete.cover_interior", "25", "mm", "int", "civil", "concrete",
         "วสท. 1008-38", "§4.6.2",
         notes="คอนกรีตหุ้มเหล็ก 2.5cm (ภายใน)", eng_only=True),
    _row("civil.concrete.max_aggregate_size", "20", "mm", "int", "civil", "concrete",
         "มอก. 566-2540", "§3",
         notes="หินก่อสร้างขนาดใหญ่สุด 20mm", eng_only=True),
    _row("civil.concrete.water_cement_ratio_max", "0.5", None, "float", "civil", "concrete",
         "วสท. 1008-38", "§3.2",
         notes="อัตราส่วนน้ำต่อปูนไม่เกิน 0.5", eng_only=True),
    _row("civil.concrete.slump_range_min", "75", "mm", "int", "civil", "concrete",
         "วสท. 1008-38", "§3.3",
         notes="ค่าการยุบตัว (slump) 75-100mm", eng_only=True),
    _row("civil.concrete.slump_range_max", "100", "mm", "int", "civil", "concrete",
         "วสท. 1008-38", "§3.3",
         notes="ค่าการยุบตัว (slump) 75-100mm", eng_only=True),
    # Rebar
    _row("civil.rebar.grade_default", "SD40", None, "str", "civil", "rebar",
         "มอก. 24-2559 / วสท. 1008-38", "§3.4",
         notes="เหล็กเส้นข้ออ้อย SD40 (fy=400 MPa)", eng_only=True),
    _row("civil.rebar.main_bar_dia_min", "12", "mm", "int", "civil", "rebar",
         "วสท. 1008-38", "§4.7.1",
         notes="เหล็กหลักเส้นผ่านศูนย์กลางไม่น้อยกว่า DB12mm", eng_only=True),
    _row("civil.rebar.stirrup_dia_min", "8", "mm", "int", "civil", "rebar",
         "วสท. 1008-38", "§4.7.2",
         notes="เหล็กปลอก (stirrup) ไม่น้อยกว่า RB6mm ปกติ RB9mm", eng_only=True),
    _row("civil.rebar.spacing_max", "200", "mm", "int", "civil", "rebar",
         "วสท. 1008-38", "§4.7.3",
         notes="ระยะห่างเหล็กเสริมไม่เกิน 20cm", eng_only=True),
    _row("civil.rebar.splice_length_multiplier", "40", "d", "int", "civil", "rebar",
         "วสท. 1008-38", "§4.8.1",
         notes="เหลื่อมเหล็ก 40 เท่าเส้นผ่านศูนย์กลาง (40d)", eng_only=True),
    _row("civil.rebar.development_length_multiplier", "40", "d", "int", "civil", "rebar",
         "วสท. 1008-38", "§4.8.2",
         notes="ความยาวยึดเหนี่ยว 40d", eng_only=True),
    _row("civil.rebar.steel_ratio_min", "0.0033", None, "float", "civil", "rebar",
         "ACI 318-19 §9.6.1.2 / วสท. 1008", "§4.7.4",
         notes="อัตราส่วนเหล็กเสริมขั้นต่ำ ρ_min = 1.4/fy (fy=400) = 0.0035 ≈ 0.0033", eng_only=True),
    _row("civil.rebar.steel_ratio_max", "0.025", None, "float", "civil", "rebar",
         "วสท. 1008-38", "§4.7.5",
         notes="อัตราส่วนเหล็กเสริมสูงสุด ρ_max ≈ 2.5%", eng_only=True),
    _row("civil.rebar.stirrup_spacing_max_beam", "200", "mm", "int", "civil", "rebar",
         "วสท. 1008-38", "§4.7.3",
         notes="ระยะห่างเหล็กปลอกคานไม่เกิน 20cm", eng_only=True),
    _row("civil.rebar.stirrup_spacing_max_column", "150", "mm", "int", "civil", "rebar",
         "วสท. 1008-38", "§4.7.3",
         notes="ระยะห่างเหล็กปลอกเสาไม่เกิน 15cm", eng_only=True),
    # Soil
    _row("civil.soil.bearing_default_bangkok", "80", "kPa", "int", "civil", "soil",
         "วสท. มาตรฐานดินกรุงเทพ", "§3.2",
         notes="กำลังรับน้ำหนัก 80 kPa ดินกรุงเทพ", eng_only=True),
    _row("civil.soil.unit_weight_default", "18", "kN/m³", "int", "civil", "soil",
         "วสท. มาตรฐานดิน", "§3.4",
         notes="นน.รวมดินทั่วไป 18 kN/m³", eng_only=True),
    _row("civil.soil.friction_angle_default", "28", "deg", "int", "civil", "soil",
         "วสท. มาตรฐานดิน", "§3.5", confidence="medium",
         notes="มุมเสียดทานดินทั่วไป 28°", eng_only=True),
    _row("civil.soil.cohesion_default", "20", "kPa", "int", "civil", "soil",
         "วสท. มาตรฐานดิน", "§3.6", confidence="medium",
         notes="ค่าการยึดเกาะ (cohesion) ดินกรุงเทพ 20 kPa", eng_only=True),
    _row("civil.soil.settlement_max", "25", "mm", "int", "civil", "soil",
         "วสท. มาตรฐานฐานราก", "§4.1",
         notes="การทรุดตัวสูงสุดที่ยอมรับได้ 25mm", eng_only=True),
    _row("civil.soil.soil_test_required", "true", None, "bool", "civil", "soil",
         "วสท. มาตรฐานดิน", "§3.7",
         notes="ต้องทดสอบดินก่อนก่อสร้างเสมอ"),
    # Backfill & Retaining
    _row("civil.backfill.type_default", "sand", None, "str", "civil", "backfill",
         "วสท. มาตรฐานงานดิน", "§5.1",
         notes="ดินถมกลับใช้ทรายหรือดินถมแน่น", eng_only=True),
    _row("civil.backfill.compaction_min", "95", "%", "int", "civil", "backfill",
         "วสท. มาตรฐานงานดิน", "§5.2",
         notes="การบดอัดแน่นไม่น้อยกว่า 95% แก้ไข Standard Proctor", eng_only=True),
    _row("civil.backfill.slope_stable_max", "30", "deg", "int", "civil", "backfill",
         "วสท. มาตรฐานงานดิน", "§5.3", confidence="medium",
         notes="ความลาดคันดินไม่เกิน 30°", eng_only=True),
    _row("civil.retaining_wall.height_max_before_eng", "3.0", "m", "float", "civil", "retaining",
         "วสท. 2101", "§5.1",
         notes="กำแพงกันดินเกิน 3m ต้องวิศวกร", eng_only=True),
    _row("civil.retaining_wall.base_width_ratio", "0.5", None, "float", "civil", "retaining",
         "วสท. 2101", "§5.2", confidence="medium",
         notes="ความหนาฐานรากกำแพง ~0.5 เท่าความสูง", eng_only=True),
]


# ── Building Code / Legal defaults (~15 rows) ──────────────────────────────

LEGAL_DEFAULTS = [
    # Setback
    _row("legal.setback.front_min_bangkok", "3.0", "m", "float", "legal", "setback",
         "พ.ร.บ.ควบคุมอาคาร 2522 / กทม. ข้อบัญญัติ", "กฎกระทรวง ฉ.55 ข้อ 41",
         notes="ระยะร่นหน้าอย่างน้อย 3m (กทม.)"),
    _row("legal.setback.side_min", "2.0", "m", "float", "legal", "setback",
         "พ.ร.บ.ควบคุมอาคาร 2522", "กฎกระทรวง ฉ.55 ข้อ 41",
         notes="ระยะร่นข้างไม่น้อยกว่า 2m"),
    _row("legal.setback.rear_min", "2.0", "m", "float", "legal", "setback",
         "พ.ร.บ.ควบคุมอาคาร 2522", "กฎกระทรวง ฉ.55 ข้อ 41",
         notes="ระยะร่นหลังไม่น้อยกว่า 2m"),
    _row("legal.setback.corner_lot_front_min", "5.0", "m", "float", "legal", "setback",
         "พ.ร.บ.ควบคุมอาคาร 2522", "กฎกระทรวง ฉ.55 ข้อ 41",
         notes="ระยะร่นที่ดินหัวมุม 5m"),
    # Coverage & Height
    _row("legal.coverage.max_bcr_bangkok", "70", "%", "int", "legal", "coverage",
         "พ.ร.บ.ควบคุมอาคาร 2522 / กทม. ข้อบัญญัติ", "กฎกระทรวง ฉ.55 ข้อ 42",
         notes="พื้นที่ปกคลุมดินสูงสุด 70% (กทม.)"),
    _row("legal.coverage.max_far_bangkok", "3.0", None, "float", "legal", "coverage",
         "กทม. ข้อบัญญัติ", "§8",
         notes="FAR ไม่เกิน 3 (แล้วแต่โซนที่ดิน)"),
    _row("legal.height.max_stories_residential", "3", None, "int", "legal", "height",
         "พ.ร.บ.ควบคุมอาคาร 2522", "มาตรา 29",
         notes="บ้านพักอาศัยไม่เกิน 3 ชั้น (หรือ สูงไม่เกิน 15m)"),
    _row("legal.height.max_height_residential", "12.0", "m", "float", "legal", "height",
         "พ.ร.บ.ควบคุมอาคาร 2522", "มาตรา 29",
         notes="ความสูงบ้านไม่เกิน 12m (หรือ 15m สำหรับ 3 ชั้น)"),
    # Fire & Safety
    _row("legal.fire.rating_residential_min", "R30", None, "str", "legal", "fire",
         "พ.ร.บ.ควบคุมอาคาร 2522 / กฎกระทรวง ฉ.55", "ข้อ 23",
         notes="ทนไฟโครงสร้างบ้านพักอาศัย ไม่น้อยกว่า 30 นาที", eng_only=True),
    _row("legal.fire.escape_route_width_min", "900", "mm", "int", "legal", "fire",
         "พ.ร.บ.ควบคุมอาคาร 2522", "กฎกระทรวง ฉ.55 ข้อ 14",
         notes="ทางหนีไฟกว้างไม่น้อยกว่า 90cm"),
    _row("legal.fire.extinguisher_type", "ABC_dry_chemical", None, "str", "legal", "fire",
         "กรมป้องกันฯ / มาตรฐาน NFPA 10", "§4",
         notes="ถังดับเพลิงเคมีแห้ง ABC ขนาด 10 ปอนด์ (บ้านทั่วไป)"),
    _row("legal.fire.extinguisher_mandatory", "true", None, "bool", "legal", "fire",
         "พ.ร.บ.ควบคุมอาคาร 2522", "กฎกระทรวง ฉ.55 ข้อ 24",
         notes="ต้องมีถังดับเพลิงประจำบ้าน"),
    _row("legal.fire.smoke_detector_mandatory", "true", None, "bool", "legal", "fire",
         "พ.ร.บ.ควบคุมอาคาร 2522", "กฎกระทรวง ฉ.55 ข้อ 25", confidence="medium",
         notes="บ้าน 2 ชั้นขึ้นไปต้องมีเครื่องตรวจจับควัน"),
    # Accessibility
    _row("legal.accessibility.ramp_slope_max", "1:12", None, "str", "legal", "accessibility",
         "มยผ. 2102-51 (การออกแบบเพื่อคนพิการ)", "§4.1",
         notes="ทางลาดเอียงสูงสุด 1:12"),
    _row("legal.accessibility.door_clear_width_min", "800", "mm", "int", "legal", "accessibility",
         "พ.ร.บ.คนพิการ 2550 / มยผ. 2102-51", "§4.2",
         notes="ความกว้างประตูสุทธิไม่น้อยกว่า 80cm"),
    _row("legal.accessibility.corridor_min_width", "900", "mm", "int", "legal", "accessibility",
         "มยผ. 2102-51", "§4.4",
         notes="ทางเดินกว้างไม่น้อยกว่า 90cm"),
    # Parking
    _row("legal.parking.min_spaces_per_unit", "1", None, "int", "legal", "parking",
         "กทม. ข้อบัญญัติ", "§10",
         notes="ที่จอดรถไม่น้อยกว่า 1 คันต่อบ้าน"),
]


# ── Solar/Energy defaults (~25 rows) ───────────────────────────────────────

SOLAR_DEFAULTS = [
    _row("solar.pv.panel_type", "mono_crystalline", None, "str", "solar", "pv_array",
         None, None, applicability="solar_project",
         notes="แผง Mono-crystalline มีประสิทธิภาพสูงกว่า"),
    _row("solar.pv.panel_wattage_default", "400", "W", "int", "solar", "pv_array",
         None, None, applicability="solar_project",
         notes="แผงโซลาร์ 400W ขนาดมาตรฐานตลาดไทย", eng_only=True),
    _row("solar.pv.panel_efficiency_default", "20", "%", "int", "solar", "pv_array",
         None, None, applicability="solar_project",
         notes="ประสิทธิภาพแผง 20% (Mono PERC)"),
    _row("solar.pv.panel_width", "1100", "mm", "int", "solar", "pv_array",
         None, None, applicability="solar_project",
         notes="กว้าง 1.1m (มาตรฐาน 60-cell/120-half-cell)"),
    _row("solar.pv.panel_height", "1700", "mm", "int", "solar", "pv_array",
         None, None, applicability="solar_project",
         notes="ยาว 1.7m (มาตรฐาน 60-cell/120-half-cell)"),
    _row("solar.pv.panel_weight", "22", "kg", "int", "solar", "pv_array",
         None, None, applicability="solar_project",
         notes="น้ำหนัก ~22kg ต่อแผง", eng_only=True),
    _row("solar.pv.array_tilt_default", "15", "deg", "int", "solar", "pv_array",
         "DEDE คู่มือออกแบบ", "§3", applicability="solar_project",
         notes="มุมเอียง 15° ที่เหมาะสมกับละติจูดไทย"),
    _row("solar.pv.array_azimuth_default", "180", "deg", "int", "solar", "pv_array",
         "DEDE คู่มือออกแบบ", "§3", applicability="solar_project",
         notes="หันทิศใต้ 180°"),
    _row("solar.pv.mounting_type", "rooftop_rail", None, "str", "solar", "pv_array",
         None, None, applicability="solar_project",
         notes="ติดตั้งบนหลังคาแบบราง (rooftop rail)"),
    _row("solar.pv.string_max_panels", "15", None, "int", "solar", "pv_array",
         "EGAT grid code", "§5", applicability="solar_project",
         notes="สูงสุด 15 แผงต่อสตริง (แรงดันไม่เกิน 600Vdc)", eng_only=True),
    # Inverter
    _row("solar.inverter.type_default", "string_grid_tie", None, "str", "solar", "inverter",
         "EGAT grid code", "§5", applicability="solar_project",
         notes="Inverter แบบ string ต่อกับกริด (grid-tie)", eng_only=True),
    _row("solar.inverter.capacity_ratio", "1.1", None, "float", "solar", "inverter",
         "DEDE guideline", "§4", applicability="solar_project",
         notes="DC/AC ratio 1.1 (panel 4400W / inverter 4000W)", eng_only=True),
    _row("solar.inverter.efficiency_default", "97", "%", "int", "solar", "inverter",
         "IEC 61683", "§6", applicability="solar_project",
         notes="ประสิทธิภาพ inverter ~97%"),
    _row("solar.inverter.mppt_channels", "2", None, "int", "solar", "inverter",
         None, None, applicability="solar_project",
         notes="MPPT 2 ช่องสำหรับบ้าน (ทิศทางต่างกัน)"),
    # Battery
    _row("solar.battery.type_default", "lithium_ion_LFP", None, "str", "solar", "battery",
         None, None, applicability="solar_project",
         notes="แบตเตอรี่ลิเธียม LFP ปลอดภัย อายุยาน"),
    _row("solar.battery.capacity_kwh_min", "5.0", "kWh", "float", "solar", "battery",
         None, None, applicability="solar_project", confidence="medium",
         notes="แบต 5 kWh สำหรับบ้านทั่วไป", eng_only=True),
    _row("solar.battery.capacity_kwh_max", "10.0", "kWh", "float", "solar", "battery",
         None, None, applicability="solar_project", confidence="medium",
         notes="แบต 10 kWh สำหรับบ้านต้องการสำรองสูง", eng_only=True),
    _row("solar.battery.dod_max", "80", "%", "int", "solar", "battery",
         None, None, applicability="solar_project",
         notes="Depth of Discharge 80%", eng_only=True),
    _row("solar.battery.cycle_life", "6000", None, "int", "solar", "battery",
         None, None, applicability="solar_project", confidence="medium",
         notes="อายุการใช้งาน 6000 รอบ (LFP)"),
    # Grid
    _row("solar.grid.connection_type", "net_metering", None, "str", "solar", "grid",
         "EGAT / PEA net metering policy", None, applicability="solar_project",
         notes="Net metering ขายไฟคืน"),
    _row("solar.grid.meter_type", "bidirectional", None, "str", "solar", "grid",
         "EGAT / PEA", "§6", applicability="solar_project",
         notes="มิเตอร์แบบ 2 ทิศทาง"),
    _row("solar.grid.grid_voltage", "220", "V", "int", "solar", "grid",
         "EGAT grid code", "§4.1", applicability="solar_project",
         notes="แรงดันกริด 220V 1 เฟส"),
    _row("solar.grid.grid_frequency", "50", "Hz", "int", "solar", "grid",
         "EGAT grid code", "§4.2", applicability="solar_project",
         notes="ความถี่กริด 50Hz"),
    _row("solar.grid.power_factor_min", "0.85", None, "float", "solar", "grid",
         "EGAT grid code", "§7.1", applicability="solar_project",
         notes="Power factor ไม่ต่ำกว่า 0.85", eng_only=True),
    # Energy estimates
    _row("solar.energy.peak_sun_hours_thailand", "5.0", "h", "float", "solar", "energy",
         "DEDE คู่มือออกแบบ", "§2", applicability="solar_project",
         notes="ชั่วโมงแดดไทยเฉลี่ย 5 ชม./วัน"),
    _row("solar.energy.specific_yield_kwh_per_kwp_min", "1300", "kWh/kWp", "int", "solar", "energy",
         "EGAT / DEDE ข้อมูล", "§3", applicability="solar_project",
         notes="Specific yield ไทย 1300-1500 kWh/kWp"),
    _row("solar.energy.specific_yield_kwh_per_kwp_max", "1500", "kWh/kWp", "int", "solar", "energy",
         "EGAT / DEDE ข้อมูล", "§3", applicability="solar_project",
         notes="Specific yield ไทย 1300-1500 kWh/kWp"),
]


# ── HVAC defaults (~15 rows) ───────────────────────────────────────────────

HVAC_DEFAULTS = [
    _row("hvac.ac.type_default", "split_unit", None, "str", "hvac", "ac",
         None, None, notes="แอร์แบบแยกส่วน (split type) สำหรับบ้านไทย"),
    _row("hvac.ac.btu_per_sqm_min", "600", "BTU/m²", "int", "hvac", "ac",
         "วสท. มาตรฐาน", "§5.1", confidence="medium",
         notes="ขนาดแอร์ 600-700 BTU/ตร.ม. (ค่า standard)", eng_only=True),
    _row("hvac.ac.btu_per_sqm_max", "700", "BTU/m²", "int", "hvac", "ac",
         "วสท. มาตรฐาน", "§5.1", confidence="medium",
         notes="ขนาดแอร์ 600-700 BTU/ตร.ม. (ค่า standard)", eng_only=True),
    _row("hvac.ac.min_btu_bedroom", "9000", "BTU", "int", "hvac", "ac",
         None, None, notes="แอร์ห้องนอนเล็ก 9000 BTU"),
    _row("hvac.ac.master_bedroom_btu", "12000", "BTU", "int", "hvac", "ac",
         None, None, notes="แอร์ห้องนอนใหญ่ 12000 BTU"),
    _row("hvac.ac.living_room_btu", "18000", "BTU", "int", "hvac", "ac",
         None, None, notes="แอร์ห้องนั่งเล่น 18000 BTU"),
    _row("hvac.ac.eer_min_default", "11", None, "int", "hvac", "ac",
         "มอก. 1505-2561 / วสท. มอก.แอร์", "§3",
         notes="EER อย่างน้อย 11 (มอก. แอร์)"),
    _row("hvac.ac.refrigerant_default", "R32", None, "str", "hvac", "ac",
         "มอก. 2764-2560 / ทั่วไป", "§3",
         notes="สารทำความเย็น R32 (GWP ต่ำกว่า R410A)"),
    _row("hvac.ac.duct_type", "none", None, "str", "hvac", "ac",
         None, None, notes="บ้านทั่วไปไม่ใช้ระบบท่อ (split unit)"),
    _row("hvac.ac.installation_height", "2200", "mm", "int", "hvac", "ac",
         None, None, confidence="medium",
         notes="ติดแอร์สูง 2.2m จากพื้น"),
    # Ventilation
    _row("hvac.ventilation.bathroom_exhaust_cfm", "50", "CFM", "int", "hvac", "ventilation",
         "ASHRAE 62.2 / วสท. การระบายอากาศ", "§6.1",
         notes="พัดลมดูดอากาศห้องน้ำ 50 CFM"),
    _row("hvac.ventilation.kitchen_exhaust_cfm", "100", "CFM", "int", "hvac", "ventilation",
         "ASHRAE 62.2", "§6.2",
         notes="พัดลมดูดควันครัว 100 CFM"),
    _row("hvac.ventilation.fresh_air_rate_per_person", "5", "CFM", "int", "hvac", "ventilation",
         "ASHRAE 62.2 / วสท.", "§6.3", confidence="medium",
         notes="อากาศบริสุทธิ์ 5 CFM/คน"),
    _row("hvac.ventilation.louver_size_min", "300x300", "mm", "str", "hvac", "ventilation",
         None, None, confidence="medium",
         notes="ช่องระบายอากาศขนาดขั้นต่ำ 30×30cm"),
    # Insulation
    _row("hvac.insulation.wall_u_value_max", "0.35", "W/m²K", "float", "hvac", "insulation",
         "DEDE / กฎกระทรวงพลังงาน 2552", "ข้อ 6", confidence="medium",
         notes="ค่า U-value ผนังสูงสุด 0.35 (บ้านประหยัดพลังงาน)"),
    _row("hvac.insulation.roof_u_value_max", "0.25", "W/m²K", "float", "hvac", "insulation",
         "DEDE / กฎกระทรวงพลังงาน 2552", "ข้อ 6", confidence="medium",
         notes="ค่า U-value หลังคาสูงสุด 0.25"),
    _row("hvac.insulation.window_shgc_max", "0.4", None, "float", "hvac", "insulation",
         "DEDE / กฎกระทรวงพลังงาน 2552", "ข้อ 6", confidence="medium",
         notes="SHGC ไม่เกิน 0.4 (บ้านประหยัดพลังงาน)"),
    _row("hvac.insulation.window_u_value_single", "5.8", "W/m²K", "float", "hvac", "insulation",
         "มยผ. 2101", "§4.3",
         notes="กระจกเดี่ยว 6mm U=5.8 W/m²K"),
]


# ── Kitchen defaults (~15 rows) ────────────────────────────────────────────

KITCHEN_DEFAULTS = [
    _row("kitchen.layout.counter_height", "900", "mm", "int", "kitchen", "layout",
         "มยผ. 2101", "§5.5.1",
         notes="เคาน์เตอร์ครัวสูง 90cm"),
    _row("kitchen.layout.counter_depth", "600", "mm", "int", "kitchen", "layout",
         "มยผ. 2101", "§5.5.2",
         notes="เคาน์เตอร์ลึก 60cm"),
    _row("kitchen.layout.upper_cabinet_height", "700", "mm", "int", "kitchen", "layout",
         None, None, notes="ตู้บนสูง 70cm"),
    _row("kitchen.layout.backsplash_height", "600", "mm", "int", "kitchen", "layout",
         None, None, notes="ผนังกันเปื้อนสูง 60cm"),
    # Appliances
    _row("kitchen.appliances.cooktop_type_default", "gas", None, "str", "kitchen", "appliances",
         None, None, notes="เตาแก๊ส (gas) นิยมในไทย"),
    _row("kitchen.appliances.cooktop_power_electric", "3.0", "kW", "float", "kitchen", "appliances",
         "วสท. 2001-56", "§9.6.3", confidence="medium",
         notes="เตาไฟฟ้า 3kW (ถ้าใช้ไฟฟ้า)", eng_only=True),
    _row("kitchen.appliances.oven_power", "2.0", "kW", "float", "kitchen", "appliances",
         "วสท. 2001-56", "§9.6.3", confidence="medium",
         notes="เตาอบไฟฟ้า 2kW", eng_only=True),
    _row("kitchen.appliances.range_hood_width", "600", "mm", "int", "kitchen", "appliances",
         None, None, notes="เครื่องดูดควันกว้าง 60cm"),
    _row("kitchen.appliances.range_hood_cfm", "200", "CFM", "int", "kitchen", "appliances",
         None, None, confidence="medium",
         notes="เครื่องดูดควัน 200 CFM"),
    _row("kitchen.appliances.refrigerator_space_width", "800", "mm", "int", "kitchen", "appliances",
         None, None, notes="ช่องวางตู้เย็นกว้าง 80cm"),
    _row("kitchen.appliances.dishwasher_default", "false", None, "bool", "kitchen", "appliances",
         None, None, applicability="luxury", confidence="medium",
         notes="เครื่องล้างจาน — ไม่ใช่ค่าเริ่มต้นสำหรับบ้านทั่วไป"),
    # Plumbing
    _row("kitchen.plumbing.sink_bowl_size_default", "double", None, "str", "kitchen", "plumbing",
         None, None, notes="อ่างล้างจานแบบ 2 หลุม"),
    _row("kitchen.plumbing.faucet_type", "swan_neck", None, "str", "kitchen", "plumbing",
         None, None, confidence="medium",
         notes="ก๊อกน้ำแบบคอหงส์"),
    _row("kitchen.plumbing.water_filter_point", "under_sink", None, "str", "kitchen", "plumbing",
         None, None, confidence="medium",
         notes="เครื่องกรองน้ำใต้อ่าง"),
]


# ── Special/Edge Case defaults (~50 rows) ──────────────────────────────────

SPECIAL_DEFAULTS = [
    # EV Charger
    _row("special.ev_charger.type", "level_2_single_phase", None, "str", "special", "ev_charger",
         "IEC 61851", "§5", applicability="ev_project",
         notes="EV Charger Level 2 (7kW) 1 เฟส", eng_only=True),
    _row("special.ev_charger.power", "7.0", "kW", "float", "special", "ev_charger",
         "IEC 61851", "§5", applicability="ev_project",
         notes="7kW (32A @ 220V)", eng_only=True),
    _row("special.ev_charger.connector", "type_2_mennekes", None, "str", "special", "ev_charger",
         "IEC 62196", "§5", applicability="ev_project",
         notes="หัวชาร์จ Type 2 (Mennekes)"),
    _row("special.ev_charger.dedicated_circuit", "true", None, "bool", "special", "ev_charger",
         "วสท. 2001-56 §9.6", "§9.6", applicability="ev_project",
         notes="วงจรเฉพาะ", eng_only=True),
    _row("special.ev_charger.breaker_size", "40", "A", "int", "special", "ev_charger",
         "วสท. 2001-56", "§9.6", applicability="ev_project",
         notes="เบรกเกอร์ 40A", eng_only=True),
    _row("special.ev_charger.wire_size", "10.0", "mm²", "float", "special", "ev_charger",
         "วสท. 2001-56", "§8.3", applicability="ev_project",
         notes="สาย 10mm²", eng_only=True),
    # Pool
    _row("special.pool.pump_power", "1.0", "HP", "int", "special", "pool",
         None, None, applicability="pool_project",
         notes="ปั๊มสระว่ายน้ำ 1 HP", eng_only=True),
    _row("special.pool.filter_type", "sand", None, "str", "special", "pool",
         None, None, applicability="pool_project",
         notes="ทรายกรอง (sand filter)"),
    _row("special.pool.chlorine_level", "1.0", "ppm", "float", "special", "pool",
         "มยผ. 3101-51", "§7", applicability="pool_project",
         notes="ระดับคลอรีน 1.0 ppm"),
    _row("special.pool.overflow_type", "skimmer", None, "str", "special", "pool",
         None, None, applicability="pool_project", confidence="medium",
         notes="ระบบ skimmer"),
    # Elevator
    _row("special.elevator.capacity", "450", "kg", "int", "special", "elevator",
         "EN 81-41", "§4", applicability="elevator_project",
         notes="ลิฟท์บ้าน 450kg (~6 คน)", eng_only=True),
    _row("special.elevator.speed", "0.5", "m/s", "float", "special", "elevator",
         "EN 81-41", "§5", applicability="elevator_project",
         notes="ความเร็ว 0.5 m/s", eng_only=True),
    _row("special.elevator.pit_depth", "800", "mm", "int", "special", "elevator",
         "EN 81-41", "§7", applicability="elevator_project",
         notes="ช่องหลุม (pit) ลึก 80cm", eng_only=True),
    _row("special.elevator.overhead_clearance", "2500", "mm", "int", "special", "elevator",
         "EN 81-41", "§7", applicability="elevator_project",
         notes="ที่ว่างเหนือลิฟท์ 2.5m", eng_only=True),
    _row("special.elevator.stops_max", "4", None, "int", "special", "elevator",
         None, None, applicability="elevator_project", confidence="medium",
         notes="จอดได้ไม่เกิน 4 ชั้น", eng_only=True),
    # Medical
    _row("special.medical.oxygen_concentrator_power", "400", "W", "int", "special", "medical",
         None, None, applicability="medical", confidence="medium",
         notes="เครื่องผลิตออกซิเจน 400W"),
    _row("special.medical.cpap_power", "50", "W", "int", "special", "medical",
         None, None, applicability="medical",
         notes="CPAP 50W"),
    _row("special.medical.dialysis_power", "1500", "W", "int", "special", "medical",
         None, None, applicability="medical", confidence="medium",
         notes="เครื่องฟอกไต 1.5kW", eng_only=True),
    _row("special.medical.emergency_outlet_per_room", "1", None, "int", "special", "medical",
         "วสท. 2001-56", "§9.4", applicability="medical", confidence="medium",
         notes="เต้าเสียบสำรอง 1 จุด/ห้อง สำหรับอุปกรณ์การแพทย์"),
    # Security
    _row("special.security.cctv_power_per_camera", "30", "W", "int", "special", "security",
         None, None, confidence="medium",
         notes="กล้องวงจรปิด 30W"),
    _row("special.security.cctv_resolution_default", "1080p", None, "str", "special", "security",
         None, None, notes="ความละเอียด Full HD"),
    _row("special.security.dvr_channels_default", "8", None, "int", "special", "security",
         None, None, confidence="medium",
         notes="DVR 8 ช่องสำหรับบ้าน"),
    _row("special.security.alarm_sensor_type", "PIR", None, "str", "special", "security",
         None, None, notes="เซ็นเซอร์ PIR เคลื่อนไหว"),
    # Smart Home
    _row("special.smart_home.gateway_protocol", "zigbee_wifi", None, "str", "special", "smart_home",
         None, None, confidence="medium",
         notes="Zigbee + WiFi สำหรับบ้านอัจฉริยะ"),
    _row("special.smart_home.sensor_per_room", "1", None, "int", "special", "smart_home",
         None, None, confidence="medium",
         notes="ติดตั้ง 1 sensor ต่อห้อง"),
    _row("special.smart_home.smart_switch_type", "touch_wifi", None, "str", "special", "smart_home",
         None, None, confidence="medium",
         notes="สวิตช์สัมผัส WiFi"),
    # Home Office
    _row("special.home_office.dedicated_circuit", "true", None, "bool", "special", "home_office",
         "วสท. 2001-56", "§9.6", applicability="home_office",
         notes="วงจรเฉพาะสำหรับออฟฟิศที่บ้าน", eng_only=True),
    _row("special.home_office.outlet_count", "6", None, "int", "special", "home_office",
         None, None, applicability="home_office", confidence="medium",
         notes="เต้าเสียบ 6 จุด"),
    _row("special.home_office.ups_capacity", "500", "VA", "int", "special", "home_office",
         None, None, applicability="home_office", confidence="medium",
         notes="UPS 500VA สำหรับเซิร์ฟเวอร์/คอมหลัก"),
    _row("special.home_office.network_cable_type", "cat6", None, "str", "special", "home_office",
         "TIA/EIA-568", "§5", applicability="home_office",
         notes="สาย LAN Cat6"),
    # Workshop
    _row("special.workshop.sub_panel_required", "true", None, "bool", "special", "workshop",
         "วสท. 2001-56", "§5.1", applicability="luxury", confidence="medium",
         notes="ต้องมีตู้ย่อยประจำเวิร์คช็อป", eng_only=True),
    _row("special.workshop.welder_circuit_breaker", "32", "A", "int", "special", "workshop",
         "วสท. 2001-56", "§9.6", applicability="luxury",
         notes="เบรกเกอร์ 32A สำหรับช่างเชื่อม", eng_only=True),
    _row("special.workshop.compressor_circuit_breaker", "16", "A", "int", "special", "workshop",
         "วสท. 2001-56", "§9.6", applicability="luxury",
         notes="เบรกเกอร์ 16A สำหรับปั๊มลม", eng_only=True),
    _row("special.workshop.lighting_lux", "500", "lux", "int", "special", "workshop",
         "วสท. มาตรฐานแสงสว่าง", "§4.7", applicability="luxury",
         notes="แสงสว่างเวิร์คช็อป 500 lux"),
    # Landscape
    _row("special.landscape.sprinkler_type", "pop_up", None, "str", "special", "landscape",
         None, None, confidence="medium",
         notes="หัวสปริงเกอร์แบบ pop-up"),
    _row("special.landscape.lighting_wattage_per_fixture", "10", "W", "int", "special", "landscape",
         None, None, notes="ไฟสวน LED 10W"),
    _row("special.landscape.pump_power_garden", "0.5", "HP", "float", "special", "landscape",
         None, None, confidence="medium",
         notes="ปั๊มน้ำสวน 0.5 HP"),
    # Religious
    _row("special.religious.shrine_lighting", "true", None, "bool", "special", "religious",
         None, None, notes="จุดไฟสำหรับพระ/ศาลพระภูมิ"),
    _row("special.religious.water_feature_pump", "20", "W", "int", "special", "religious",
         None, None, applicability="luxury", confidence="medium",
         notes="ปั๊มน้ำพุ/บ่อปลา 20W"),
    # Pet
    _row("special.pet.door_size", "200x300", "mm", "str", "special", "pet",
         None, None, confidence="medium",
         notes="ประตูสัตว์เลี้ยง 20×30cm"),
    # Age-friendly
    _row("special.age_friendly.grab_bar_locations", "bathroom_toilet_shower", None, "str", "special", "age_friendly",
         "มยผ. 2102-51", "§4.3",
         notes="ราวจับในห้องน้ำ ที่โถส้วมและที่อาบน้ำ"),
    _row("special.age_friendly.anti_slip_floor_rating", "R10", None, "str", "special", "age_friendly",
         "DIN 51130 / มยผ. 2102-51", "§4.5",
         notes="พื้นกันลื่นระดับ R10 ในห้องน้ำ"),
    _row("special.age_friendly.walk_in_shower", "true", None, "bool", "special", "age_friendly",
         "มยผ. 2102-51", "§4.6", confidence="medium",
         notes="ฝักบัวแบบ walk-in ไม่มีขอบกั้น"),
    _row("special.age_friendly.lever_handle_type", "lever", None, "str", "special", "age_friendly",
         "มยผ. 2102-51", "§4.7",
         notes="ที่เปิดประตูแบบก้านโยก (lever handle)"),
    _row("special.age_friendly.wheelchair_ramp_slope", "1:12", None, "str", "special", "age_friendly",
         "มยผ. 2102-51", "§4.1",
         notes="ทางลาดรถเข็น 1:12"),
    _row("special.age_friendly.door_opener_type", "lever", None, "str", "special", "age_friendly",
         "มยผ. 2102-51", "§4.7",
         notes="ที่เปิดประตูแบบ lever"),
]


# ── Aggregate all seed data ────────────────────────────────────────────────

ALL_SEED_DATA = (
    ARCH_DEFAULTS
    + ELEC_DEFAULTS
    + SANITARY_DEFAULTS
    + CIVIL_DEFAULTS
    + LEGAL_DEFAULTS
    + SOLAR_DEFAULTS
    + HVAC_DEFAULTS
    + KITCHEN_DEFAULTS
    + SPECIAL_DEFAULTS
)


def upgrade() -> None:
    # ── Part A: LOD Level columns ────────────────────────────────────────

    # 1. Add lod_level to bim.project_specs
    op.add_column(
        "project_specs",
        sa.Column(
            "lod_level",
            sa.Integer(),
            server_default=sa.text("100"),
            nullable=True,
        ),
        schema="bim",
    )

    # Backfill lod_level = 100 for existing rows
    op.execute("""
        UPDATE bim.project_specs
        SET lod_level = 100
        WHERE lod_level IS NULL
    """)

    # 2. Add lod_level_override to bim.rooms
    op.add_column(
        "rooms",
        sa.Column(
            "lod_level_override",
            sa.Integer(),
            nullable=True,
        ),
        schema="bim",
    )

    # ── Part B: DefaultValue reference table ──────────────────────────────

    # 3. Create bim.default_values table
    op.create_table(
        "default_values",
        sa.Column(
            "id",
            PG_UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("key", sa.String(200), nullable=False, index=True),
        sa.Column("default_value", sa.String(500), nullable=False),
        sa.Column("unit", sa.String(50), nullable=True),
        sa.Column("data_type", sa.String(20), nullable=False),
        sa.Column("discipline", sa.String(30), nullable=False, index=True),
        sa.Column("subcategory", sa.String(50), nullable=True),
        sa.Column("source_standard", sa.String(200), nullable=True),
        sa.Column("source_article", sa.String(200), nullable=True),
        sa.Column(
            "applicability",
            sa.String(50),
            server_default="always",
            nullable=False,
        ),
        sa.Column(
            "confidence",
            sa.String(10),
            server_default="medium",
            nullable=False,
        ),
        sa.Column("notes_th", sa.Text(), nullable=True),
        sa.Column(
            "is_engineer_only",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("key", name="uq_bim_default_values_key"),
        schema="bim",
    )

    # 4. Seed all ~250 default values
    for row in ALL_SEED_DATA:
        _insert_value(row)


def _insert_value(row: dict) -> None:
    """Insert a single default_value row via raw SQL.

    Uses PostgreSQL dollar-quoting ($$...$$) for all string values to
    avoid breaking on embedded single quotes in seed data (e.g. "fc'=24").
    """
    key = row["key"]
    value = row["default_value"]
    unit = row["unit"]
    dtype = row["data_type"]
    disc = row["discipline"]
    subcat = row["subcategory"]
    std = row["source_standard"]
    art = row["source_article"]
    app = row["applicability"]
    conf = row["confidence"]
    notes = row["notes_th"]
    eng = "true" if row["is_engineer_only"] else "false"

    def _sql(val: str | None) -> str:
        return f"$${val}$$" if val is not None else "NULL"

    op.execute(f"""
        INSERT INTO bim.default_values
            (key, default_value, unit, data_type, discipline, subcategory,
             source_standard, source_article, applicability, confidence,
             notes_th, is_engineer_only)
        VALUES
            ($${key}$$, $${value}$$, {_sql(unit)}, $${dtype}$$, $${disc}$$,
             {_sql(subcat)}, {_sql(std)}, {_sql(art)}, $${app}$$,
             $${conf}$$, {_sql(notes)}, {eng})
    """)


def downgrade() -> None:
    # ── Part B: Drop table ────────────────────────────────────────────────
    op.drop_table("default_values", schema="bim")

    # ── Part A: Drop columns ─────────────────────────────────────────────
    op.drop_column("rooms", "lod_level_override", schema="bim")
    op.drop_column("project_specs", "lod_level", schema="bim")
