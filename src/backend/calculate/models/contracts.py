"""Contract models for the SCAFFOLD Electrical Calculation Engine.

Pydantic v2 models defining the complete data pipeline:
  - Input contracts (RoomSpec, LoadSpec, PanelSpec, SiteContext, DesignRequest)
  - Output contracts (WireSizingResult, BreakerSelection, ConduitSizingResult,
    ComplianceIssue, CircuitGroup, DesignResult)

References:
    NEC NFPA 70 — National Electrical Code
    IEC 60364 — Low-voltage electrical installations
    วสท. 2564 — มาตรฐานการติดตั้งทางไฟฟ้าสำหรับประเทศไทย
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ──────────────────────────────────────────────────────────────────────────────
#  Utility
# ──────────────────────────────────────────────────────────────────────────────


def _utc_now() -> datetime:
    """Return current UTC time with timezone info (Python 3.12+ compatible)."""
    return datetime.now(timezone.utc)


# ──────────────────────────────────────────────────────────────────────────────
#  Enumerations
# ──────────────────────────────────────────────────────────────────────────────


class LoadType(str, Enum):
    """ประเภทของโหลดไฟฟ้า — Electrical load type classification.

    References:
        NEC Article 220 — Branch-circuit, feeder, and service calculations
        วสท. 2564 หมวด 3 — การคำนวณโหลดวงจรย่อยและวงจรป้อน
    """

    LIGHTING = "lighting"
    """ระบบแสงสว่าง — Lighting loads (NEC 220.42)"""

    RECEPTACLE = "receptacle"
    """เต้ารับ — Receptacle / general-purpose outlets (NEC 220.44)"""

    HVAC = "hvac"
    """ระบบปรับอากาศ — Heating, ventilation, and air conditioning (NEC 220.82(C))"""

    MOTOR = "motor"
    """มอเตอร์ — Motor loads (NEC 430)"""

    APPLIANCE = "appliance"
    """เครื่องใช้ไฟฟ้า — Fixed / stationary appliances (NEC 422)"""

    WATER_HEATER = "water_heater"
    """เครื่องทำน้ำอุ่น / เครื่องทำน้ำร้อน — Water heater (NEC 422.13)"""

    EV_CHARGER = "ev_charger"
    """ที่ชาร์จรถยนต์ไฟฟ้า — Electric vehicle supply equipment (NEC 625)"""

    SOLAR = "solar"
    """ระบบโซลาร์เซลล์ — Solar photovoltaic (NEC 690)"""

    PUMP = "pump"
    """ปั๊มน้ำ — Pump (NEC 430 / NEC 680)"""

    OTHER = "other"
    """อื่นๆ — Other / miscellaneous loads"""


class VoltageType(str, Enum):
    """ประเภทแรงดันไฟฟ้า — Voltage system classification.

    ครอบคลุมทั้งมาตรฐานไทย (230V 1PH / 400V 3PH) และมาตรฐานสากล

    References:
        IEC 60038 — Standard voltages
        วสท. 2564 หมวด 1 — แรงดันไฟฟ้ามาตรฐาน
        NEC Article 200 — Use and identification of grounded conductors
    """

    # Thai / IEC Standard
    SINGLE_PHASE_230V = "230V_1PH"
    """230V เฟสเดียว — Thai residential standard (IEC 60038)"""

    THREE_PHASE_400V = "400V_3PH"
    """400V สามเฟส — Thai commercial / industrial standard (IEC 60038)"""

    # US / NEC Standard
    SINGLE_PHASE_120V = "120V_1PH"
    """120V 1-phase — US standard residential receptacle voltage"""

    SINGLE_PHASE_240V = "240V_1PH"
    """240V 1-phase — US standard residential large appliance voltage"""

    THREE_PHASE_208V = "208V_3PH"
    """208V 3-phase — US standard commercial wye voltage"""

    THREE_PHASE_480V = "480V_3PH"
    """480V 3-phase — US standard industrial voltage"""


class BreakerType(str, Enum):
    """ประเภทเซอร์กิตเบรกเกอร์ — Circuit breaker type classification.

    References:
        NEC Article 240 — Overcurrent protection
        NEC Article 210.8 — GFCI requirements
        NEC Article 210.12 — AFCI requirements
        วสท. 2564 หมวด 5 — อุปกรณ์ป้องกัน
    """

    STANDARD = "standard"
    """เบรกเกอร์มาตรฐาน — Standard thermal-magnetic breaker"""

    GFCI = "gfci"
    """เบรกเกอร์กันดูด — Ground-fault circuit interrupter (NEC 210.8)"""

    AFCI = "afci"
    """เบรกเกอร์กันอาร์ก — Arc-fault circuit interrupter (NEC 210.12)"""

    RCBO = "rcbo"
    """เบรกเกอร์กันดูด+โอเวอร์โหลด — Residual current breaker with overcurrent"""

    MAIN = "main"
    """เบรกเกอร์ใหญ่ — Main breaker / service disconnect (NEC 230)"""


class ConductorMaterial(str, Enum):
    """วัสดุตัวนำไฟฟ้า — Conductor material.

    References:
        NEC Table 310.16 — Ampacities for copper and aluminum conductors
        IEC 60228 — Conductors of insulated cables
    """

    COPPER = "copper"
    """ทองแดง — Copper"""

    ALUMINUM = "aluminum"
    """อะลูมิเนียม — Aluminum"""


# ──────────────────────────────────────────────────────────────────────────────
#  Input Models
# ──────────────────────────────────────────────────────────────────────────────


class RoomSpec(BaseModel):
    """ข้อกำหนดของห้อง — Room specification.

    ใช้ระบุห้องหรือพื้นที่ในอาคาร เพื่อการคำนวณโหลดตามพื้นที่
    และการจัดกลุ่มวงจรย่อย

    References:
        NEC Article 220.82 — Dwelling unit load calculation by floor area
        วสท. 2564 หมวด 3 — การคำนวณโหลดตามพื้นที่ใช้งาน
    """

    room_id: str = Field(..., description="รหัสห้องที่ไม่ซ้ำกัน / Unique room identifier")
    name: str = Field(..., description="ชื่อห้อง / Room name (e.g., ห้องนอนหลัก)")
    room_type: str = Field(
        ...,
        description="ประเภทห้อง / Room type code (e.g., bedroom, living_room, kitchen, bathroom)",
    )
    template_code: Optional[str] = Field(
        None,
        description="รหัสเทมเพลตโหลดสำหรับห้องนี้ / Optional template code for load presets",
    )
    area_sqm: float = Field(
        ..., ge=0.0, description="พื้นที่ห้อง (ตารางเมตร) / Room area (m²)"
    )
    floor: int = Field(
        default=1,
        ge=0,
        description="ชั้นของห้อง / Floor number (0 = basement, 1 = ground, 2+ = upper floors)",
    )


class LoadSpec(BaseModel):
    """ข้อกำหนดโหลดไฟฟ้า — Electrical load specification.

    ใช้ระบุรายละเอียดของโหลดไฟฟ้าแต่ละจุด เพื่อการคำนวณ
    - กระแสโหลด (Load current)
    - แรงดันตก (Voltage drop — วสท. 2564)
    - ขนาดเซอร์กิตเบรกเกอร์ (Breaker sizing)
    - การจัดกลุ่มวงจร (Circuit grouping)

    References:
        NEC Article 220 — Load calculations
        วสท. 2564 หมวด 3.2 — การคำนวณโหลดวงจรย่อย
    """

    load_id: str = Field(
        ..., description="รหัสโหลดที่ไม่ซ้ำกัน / Unique load identifier"
    )
    room_id: str = Field(
        ..., description="รหัสห้องที่โหลดนี้ตั้งอยู่ / Room ID where this load is located"
    )
    device_code: Optional[str] = Field(
        None,
        description="รหัสอุปกรณ์ในแค็ตตาล็อก (ถ้ามี) / Device catalog code (optional)",
    )
    qty: int = Field(
        default=1, ge=1, description="จำนวนโหลดชนิดนี้ / Quantity of this load"
    )
    power_watts: float = Field(
        ..., ge=0.0, description="กำลังไฟฟ้าต่อหน่วย (วัตต์) / Power per unit (watts)"
    )
    load_type: LoadType = Field(
        ..., description="ประเภทโหลด / Type of electrical load"
    )
    voltage: VoltageType = Field(
        ..., description="แรงดันไฟฟ้าที่โหลดนี้ใช้งาน / Operating voltage"
    )
    is_continuous: bool = Field(
        default=False,
        description="เป็นโหลดต่อเนื่อง (≥3 ชม.) หรือไม่ / Continuous load indicator (NEC 100)",
    )
    power_factor: float = Field(
        default=0.85,
        ge=0.0,
        le=1.0,
        description="ตัวประกอบกำลัง / Power factor (default 0.85 for general loads)",
    )
    floor: int = Field(
        default=1, ge=0, description="ชั้นที่โหลดตั้งอยู่ / Floor where load is located"
    )
    branch_distance_m: Optional[float] = Field(
        None,
        description="ระยะทางจากตู้จ่ายถึงโหลด (เมตร) สำหรับคำนวณแรงดันตก / "
        "Distance from distribution board to load (meters) for voltage drop calc. "
        "ถ้าไม่มีค่าจะใช้ค่าเริ่มต้นตามประเภทอาคาร",
    )


class PanelSpec(BaseModel):
    """ข้อกำหนดตู้ไฟฟ้า — Electrical panel / distribution board specification.

    References:
        NEC Article 408 — Switchboards and panelboards
        NEC Article 230 — Services
        วสท. 2564 หมวด 7 — การติดตั้งตู้ไฟฟ้า
    """

    id: str = Field(
        ..., description="รหัสตู้ไฟฟ้าที่ไม่ซ้ำกัน / Unique panel identifier (e.g., 'MDB', 'DB-1')"
    )
    name: str = Field(..., description="ชื่อตู้ไฟฟ้า / Panel name (e.g., 'Main Distribution Board')")
    voltage: VoltageType = Field(
        ..., description="แรงดันไฟฟ้าของตู้ / Panel voltage"
    )
    main_breaker_rating: int = Field(
        ..., ge=0, description="พิกัดเบรกเกอร์ใหญ่ของตู้ (แอมป์) / Main breaker rating (amps)"
    )
    number_of_circuits: int = Field(
        ..., ge=1, description="จำนวนวงจรสูงสุดที่ตู้รองรับได้ / Maximum number of circuits"
    )
    feeds: List[str] = Field(
        default_factory=list,
        description="รหัสของ LoadSpec ที่ป้อนจากตู้นี้ / List of LoadSpec IDs fed by this panel",
    )


class SiteContext(BaseModel):
    """บริบทของสถานที่ติดตั้ง — Site and installation context.

    ใช้สำหรับการคำนวณ:
    - การลดทอนพิกัด (Derating) — NEC 310.15 / IEC 60364-5-52
    - ระดับกระแสลัดวงจร (Short-circuit kA rating)
    - สภาพแวดล้อมการติดตั้ง

    References:
        NEC Article 310.15 — Ampacity derating factors
        NEC Article 110.9 — Interrupting ratings
        วสท. 2564 หมวด 2 — การติดตั้งสายไฟฟ้า
    """

    distance_to_transformer: Optional[float] = Field(
        None,
        ge=0.0,
        description="ระยะทางจากหม้อแปลงถึงอาคาร (เมตร) / Distance from transformer to building (m)",
    )
    installation_area: Optional[str] = Field(
        None,
        description="ลักษณะพื้นที่ติดตั้ง / Installation area type: "
        "'indoor', 'outdoor', 'underground', 'cable_tray', 'conduit_buried'",
    )
    panel_type: Optional[str] = Field(
        None,
        description="ประเภทตู้ไฟฟ้า / Panel enclosure type: "
        "'flush_mounted', 'surface_mounted', 'weatherproof'",
    )
    conduit_grouping: Optional[int] = Field(
        None,
        ge=1,
        description="จำนวนท่อร้อยสายที่อยู่ติดกัน / Number of conduits grouped together "
        "สำหรับคำนวณ grouping factor (DF001)",
    )


class DesignRequest(BaseModel):
    """คำขอออกแบบระบบไฟฟ้า — Full electrical design request.

    ข้อมูลเข้า (Input) ที่ครบถ้วนสำหรับการคำนวณออกแบบระบบไฟฟ้า
    ประกอบด้วยข้อมูลห้อง โหลด ตู้ไฟฟ้า และบริบทของสถานที่

    References:
        NEC Article 220 — Branch-circuit, feeder, and service calculations
        NEC Article 215 — Feeders
        NEC Article 230 — Services
        วสท. 2564 หมวด 3 — การคำนวณโหลด
    """

    session_id: str = Field(
        ..., description="รหัส Session ที่ไม่ซ้ำกัน / Unique session identifier"
    )
    project_name: str = Field(
        ..., description="ชื่อโครงการ / Project name"
    )
    building_type: Optional[str] = Field(
        None,
        description="ประเภทอาคาร: บ้านเดี่ยว_1ชั้น, บ้านเดี่ยว_2ชั้น, "
        "ทาวน์เฮ้าส์, คอนโด, อาคารพาณิชย์, โรงงาน ฯลฯ / "
        "Building type for default distance lookup",
    )
    service_voltage: VoltageType = Field(
        ..., description="แรงดันไฟฟ้าบริการของการไฟฟ้า / Utility service voltage"
    )
    utility_service_size: int = Field(
        ..., ge=0, description="ขนาดมิเตอร์ / ขนาดบริการ (แอมป์) / Utility service size (amps)"
    )
    rooms: List[RoomSpec] = Field(
        default_factory=list,
        description="รายการห้องในโครงการ / List of rooms in the project",
    )
    loads: List[LoadSpec] = Field(
        default_factory=list,
        description="รายการโหลดไฟฟ้าทั้งหมด / List of all electrical loads",
    )
    panels: List[PanelSpec] = Field(
        default_factory=list,
        description="รายการตู้ไฟฟ้าทั้งหมด / List of all electrical panels",
    )
    site_context: Optional[SiteContext] = Field(
        None,
        description="บริบทสถานที่ติดตั้ง / Site and installation context for derating & safety",
    )
    floor_distances: Optional[Dict[int, float]] = Field(
        None,
        description="ระยะทางเริ่มต้นตามชั้น (เมตร) / Default feeder distance per floor (meters)",
    )
    created_at: datetime = Field(
        default_factory=_utc_now,
        description="เวลาที่สร้างคำขอ / Request creation timestamp (UTC)",
    )
    metadata: Optional[Dict[str, Any]] = Field(
        None, description="ข้อมูลเพิ่มเติม / Additional metadata"
    )


# ──────────────────────────────────────────────────────────────────────────────
#  Output Models
# ──────────────────────────────────────────────────────────────────────────────


class WireSizingResult(BaseModel):
    """ผลการคำนวณขนาดสายไฟฟ้า — Wire sizing calculation result.

    References:
        NEC Table 310.16 — Conductor ampacities
        NEC Article 215.2(A)(1) — Feeder minimum ampacity
        NEC Article 210.19(A)(1) — Branch circuit ampacity
        วสท. 2564 หมวด 2.3 — การเลือกขนาดสายไฟฟ้า
    """

    wire_size: str = Field(
        ..., description="ขนาดสายไฟฟ้า (AWG/kcmil) / Wire size designation (e.g., '12', '1/0', '250')"
    )
    ampacity: int = Field(
        ..., ge=0, description="พิกัดกระแสของสายที่ 75°C (แอมป์) / Base conductor ampacity at 75°C (amps)"
    )
    derated_ampacity: Optional[float] = Field(
        None,
        ge=0.0,
        description="พิกัดกระแสหลังลดทอน (แอมป์) / Ampacity after derating factors",
    )
    voltage_drop: float = Field(
        ..., ge=0.0, description="แรงดันตก (โวลต์) / Voltage drop (volts)"
    )
    voltage_drop_percent: float = Field(
        ..., ge=0.0, le=100.0, description="แรงดันตก (% ของแรงดันระบบ) / Voltage drop as percentage of system voltage"
    )
    material: ConductorMaterial = Field(
        ..., description="วัสดุตัวนำ / Conductor material (copper / aluminum)"
    )
    sized_for: str = Field(
        ..., description="เหตุผลที่เลือกขนาดนี้ / Sizing justification (e.g., 'ampacity', 'voltage_drop', 'min_code')"
    )


class BreakerSelection(BaseModel):
    """ผลการเลือกเซอร์กิตเบรกเกอร์ — Breaker selection result.

    References:
        NEC Article 240.6(A) — Standard ampere ratings
        NEC Article 210.8 — GFCI requirements
        NEC Article 210.12 — AFCI requirements
        NEC Article 430.52 — Motor branch-circuit short-circuit protection
        วสท. 2564 หมวด 5 — การเลือกอุปกรณ์ป้องกันกระแสเกิน
    """

    breaker_rating: int = Field(
        ..., ge=0, description="พิกัดกระแสของเบรกเกอร์ (แอมป์) / Breaker ampere rating"
    )
    poles: int = Field(
        ..., ge=1, le=4, description="จำนวนขั้ว / Number of poles (1, 2, 3, or 4)"
    )
    breaker_type: BreakerType = Field(
        ..., description="ประเภทเบรกเกอร์ / Type of circuit breaker"
    )
    load_current: float = Field(
        ..., ge=0.0, description="กระแสโหลดที่เบรกเกอร์นี้ป้องกัน (แอมป์) / Load current being protected (amps)"
    )
    ka_rating: Optional[float] = Field(
        None,
        ge=0.0,
        description="พิกัด interrupting capacity (kA) / Short-circuit interrupting rating (kA)",
    )


class ConduitSizingResult(BaseModel):
    """ผลการคำนวณขนาดท่อร้อยสายไฟฟ้า — Conduit sizing result.

    References:
        NEC Chapter 9, Table 1 — Maximum fill percentages
        NEC Chapter 9, Table 4 — Conduit dimensions
        วสท. 2564 หมวด 4 — การเลือกขนาดท่อร้อยสาย
    """

    conduit_size: str = Field(
        ..., description="ขนาดท่อ (trade size) / Conduit trade size (e.g., '3/4', '1', '2')"
    )
    fill_percentage: float = Field(
        ..., ge=0.0, le=100.0, description="เปอร์เซ็นต์การบรรจุ / Conduit fill percentage"
    )
    max_fill_percentage: float = Field(
        ..., ge=0.0, le=100.0, description="เปอร์เซ็นต์การบรรจุสูงสุดที่允许 / Maximum allowed fill percentage"
    )
    is_compliant: bool = Field(
        ...,
        description="ผ่านเกณฑ์การบรรจุหรือไม่ / Whether the fill is within code limits",
    )
    wire_details: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="รายละเอียดสายไฟฟ้าในท่อ / Details of conductors inside conduit",
    )


class ComplianceIssue(BaseModel):
    """รายการข้อบกพร่องด้านมาตรฐาน — Code compliance issue.

    References:
        วสท. 2564 — มาตรฐานการติดตั้งทางไฟฟ้าสำหรับประเทศไทย
        NEC NFPA 70 — National Electrical Code
        IEC 60364 — Low-voltage electrical installations
    """

    code: str = Field(
        ..., description="รหัสมาตรฐานที่อ้างอิง / Standard code reference (e.g., 'วสท.2564_2.3', 'NEC_210.19')"
    )
    severity: str = Field(
        ..., description="ระดับความรุนแรง / Severity level: 'critical', 'warning', 'info'"
    )
    message: str = Field(
        ..., description="รายละเอียดข้อบกพร่อง / Description of the compliance issue"
    )
    affected_components: List[str] = Field(
        default_factory=list,
        description="รหัสส่วนประกอบที่ได้รับผลกระทบ / IDs of affected components (load_ids, panel_ids, etc.)",
    )


class CircuitGroup(BaseModel):
    """กลุ่มวงจรย่อย — Grouped branch circuit.

    ใช้สำหรับจัดกลุ่มโหลดเข้าด้วยกันเป็นวงจรย่อยเดียวกัน
    เพื่อการคำนวณขนาดสาย เกอร์กิตเบรกเกอร์ และแรงดันตก

    References:
        NEC Article 210 — Branch circuits
        NEC Article 220 — Load calculations for branch circuits
        วสท. 2564 หมวด 3.2 — วงจรย่อย
    """

    circuit_id: str = Field(
        ..., description="รหัสวงจรที่ไม่ซ้ำกัน / Unique circuit identifier (e.g., 'CKT-001')"
    )
    circuit_name: str = Field(
        ..., description="ชื่อวงจร / Circuit name (e.g., 'วงจรปลั๊กไฟห้องนั่งเล่น')"
    )
    circuit_type: str = Field(
        ...,
        description="ประเภทวงจร / Circuit type: 'lighting', 'receptacle', 'appliance', "
        "'hvac', 'motor', 'water_heater', 'ev_charger', 'pump', 'general'",
    )
    loads: List[str] = Field(
        default_factory=list,
        description="รายการ load_id ที่รวมอยู่ในวงจรนี้ / List of load_ids in this circuit",
    )
    total_current: float = Field(
        ..., ge=0.0, description="กระแสรวมของวงจร (แอมป์) / Total circuit current (amps)"
    )
    total_power: float = Field(
        ..., ge=0.0, description="กำลังไฟฟ้ารวมของวงจร (วัตต์) / Total circuit power (watts)"
    )
    voltage: VoltageType = Field(
        ..., description="แรงดันไฟฟ้าของวงจร / Circuit voltage"
    )
    panel_id: Optional[str] = Field(
        None,
        description="รหัสตู้จ่ายที่วงจรนี้ต่ออยู่ / Panel ID this circuit connects to",
    )


class DesignResult(BaseModel):
    """ผลการออกแบบระบบไฟฟ้า — Complete electrical design result.

    ข้อมูลออก (Output) ที่ครบถ้วนจากการคำนวณออกแบบระบบไฟฟ้า
    ประกอบด้วยผลลัพธ์ทั้งหมดสำหรับรายงานและการตรวจสอบมาตรฐาน

    References:
        วสท. 2564 — มาตรฐานการติดตั้งทางไฟฟ้าสำหรับประเทศไทย
        NEC NFPA 70 — National Electrical Code
        IEC 60364 — Low-voltage electrical installations
    """

    request_id: str = Field(
        ...,
        description="รหัสคำขอที่สอดคล้องกับ session_id ใน DesignRequest / Matching session_id from DesignRequest",
    )
    calculations: Dict[str, Any] = Field(
        default_factory=dict,
        description="ผลการคำนวณทั้งหมดแบบละเอียด / Detailed calculation results",
    )
    wire_sizing: Dict[str, WireSizingResult] = Field(
        default_factory=dict,
        description="ผลการออกแบบขนาดสายไฟฟ้า (key = load_id หรือ circuit_id) / Wire sizing per load or circuit",
    )
    breaker_selections: Dict[str, BreakerSelection] = Field(
        default_factory=dict,
        description="ผลการเลือกเซอร์กิตเบรกเกอร์ (key = load_id หรือ circuit_id) / Breaker selections per load or circuit",
    )
    conduit_sizing: Dict[str, ConduitSizingResult] = Field(
        default_factory=dict,
        description="ผลการออกแบบขนาดท่อร้อยสาย (key = circuit_id) / Conduit sizing per circuit",
    )
    compliance_report: Dict[str, List[ComplianceIssue]] = Field(
        default_factory=dict,
        description="รายงานการตรวจสอบมาตรฐาน (key = หมวด/ประเภท) / Compliance issues grouped by category",
    )
    grouped_circuits: List[CircuitGroup] = Field(
        default_factory=list,
        description="วงจรย่อยที่จัดกลุ่มแล้ว / Grouped branch circuits",
    )
    warnings: List[str] = Field(
        default_factory=list,
        description="คำเตือน / Warning messages (non-critical issues)",
    )
    errors: List[str] = Field(
        default_factory=list,
        description="ข้อผิดพลาด / Error messages (critical issues preventing calculation)",
    )
    completed_at: datetime = Field(
        default_factory=_utc_now,
        description="เวลาที่เสร็จสิ้นการคำนวณ / Calculation completion timestamp (UTC)",
    )
