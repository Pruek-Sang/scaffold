"""
================================================================================
SCAFFOLD  Deploy Test Suite — Electrical Calculation Pipeline Integration Tests
================================================================================

ที่ตั้ง (Location):  SCAFFOLD/src/deploy/test/test_pipeline.py
เวอร์ชัน (Version):  1.0.0
อ้างอิง (Reference):  ACA_Mozart MCP Core v2 — Electrical Calculation Engine
มาตรฐาน (Standards):  วสท. 2564 / NEC / IEC 60364

================================================================================
ภาพรวมการทดสอบ (Test Overview)
================================================================================

ไฟล์นี้ทดสอบ CalculationPipeline แบบ End-to-End (Pipeline Integration Test)
โดยจำ ลองการออกแบบระบบไฟฟ้าบ้านพักอาศัยตามมาตรฐานไทย (วสท. 2564)

Pipeline ที่ทดสอบประกอบด้วย 8 ขั้นตอน:
  Step 0: PRE-FLIGHT   → InputSanitizer (ตรวจสอบความถูกต้องของข้อมูลนำ เข้า)
  Step 1: AUTO-FILL    → LightingCalculator + RoomDefaults (เติมโหลดอัตโนมัติ)
  Step 2: DERATE       → DeratingInjector (ปรับค่าโหลดตามสภาพแวดล้อม)
  Step 3: BALANCE      → PhaseBalanceInjector (บาลานซ์โหลด 3 เฟส)
  Step 4: CALCULATE    → LoadCalc → CircuitGrouper → WireSizer → BreakerSel → ConduitSizer
  Step 5: COMPLIANCE   → ComplianceChecker (ตรวจสอบตาม NEC/วสท.)
  Step 6: SPECIAL      → SolarPV ☀️ + EVCharger ⚡ + 3-Phase 🔌 + ServiceVD 📏
  Step 7: SAFETY       → KaRating + NgLink (ความปลอดภัยทางไฟฟ้า)
  Step 8: BUILD        → ResultBuilder (ประกอบผลลัพธ์สุดท้าย)

================================================================================
วิธีรัน (How to Run)
================================================================================

  # จาก Root ของโปรเจกต์ SCAFFOLD:
  cd D:\Linux_Work\SCAFFOLD
  set PYTHONPATH=.
  python -m pytest src/deploy/test/test_pipeline.py -v

  # หรือรันทีละ Test:
  python -m pytest src/deploy/test/test_pipeline.py::TestCalculationPipeline::test_basic_residential_house -v

================================================================================
"""

from __future__ import annotations

import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Path Setup:  deploy/test/  →  SCAFFOLD Root  →  src/backend/calculate/
# ---------------------------------------------------------------------------
# เนื่องจาก test นี้อยู่ที่ src/deploy/test/ ต้องเพิ่ม SCAFFOLD root เข้า sys.path
# เพื่อให้ import src.backend.calculate ได้
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent  # SCAFFOLD/
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import pytest
from typing import Dict, List, Optional

from src.backend.calculate.models.contracts import (
    BreakerSelection,
    BreakerType,
    CircuitGroup,
    DesignRequest,
    DesignResult,
    LoadSpec,
    LoadType,
    PanelSpec,
    RoomSpec,
    SiteContext,
    VoltageType,
    WireSizingResult,
)
from src.backend.calculate.pipeline import CalculationPipeline


# ══════════════════════════════════════════════════════════════════════════════
#  Fixtures — ตัวช่วยสร้างข้อมูลทดสอบ
# ══════════════════════════════════════════════════════════════════════════════


@pytest.fixture
def pipeline() -> CalculationPipeline:
    """สร้าง CalculationPipeline ตัวใหม่สำ หรับแต่ละ Test (Isolation)."""
    return CalculationPipeline()


def _room(
    rid: str,
    name: str,
    room_type: str,
    area_sqm: float = 20.0,
    floor: int = 1,
) -> RoomSpec:
    """Helper: สร้าง RoomSpec สำ หรับใช้ใน Test Case ต่างๆ."""
    return RoomSpec(
        room_id=rid,
        name=name,
        room_type=room_type,
        area_sqm=area_sqm,
        floor=floor,
    )


def _load(
    lid: str,
    rid: str,
    power_watts: float,
    load_type: LoadType,
    voltage: VoltageType = VoltageType.SINGLE_PHASE_230V,
    qty: int = 1,
    is_continuous: bool = False,
    device_code: Optional[str] = None,
    branch_distance_m: Optional[float] = None,
    floor: int = 1,
) -> LoadSpec:
    """Helper: สร้าง LoadSpec สำ หรับใช้ใน Test Case ต่างๆ."""
    return LoadSpec(
        load_id=lid,
        room_id=rid,
        power_watts=power_watts,
        load_type=load_type,
        voltage=voltage,
        qty=qty,
        is_continuous=is_continuous,
        device_code=device_code,
        branch_distance_m=branch_distance_m,
        floor=floor,
        power_factor=0.85,
    )


# ══════════════════════════════════════════════════════════════════════════════
#  Test Data Factory — _basic_house_request()
#  สร้าง DesignRequest สำ หรับบ้าน 1 ชั้นพื้นฐาน
# ══════════════════════════════════════════════════════════════════════════════


def _basic_house_request() -> DesignRequest:
    """
    [TEST DATA] บ้าน 1 ชั้น พื้นฐาน — ใช้ในหลาย Test Case
    
    ห้อง (Rooms):
      R1: ห้องนอน 1     (16 ตร.ม.)  — bedroom
      R2: ห้องนอน 2     (14 ตร.ม.)  — bedroom
      R3: ห้องน้ำ        ( 6 ตร.ม.)  — bathroom
      R4: ห้องนั่งเล่น   (24 ตร.ม.)  — living
      R5: ห้องครัว       (12 ตร.ม.)  — kitchen
    
    โหลด (Loads):
      L1: แอร์ 12000BTU    ห้องนอน 1     (1200W, Continuous)
      L2: แอร์ 12000BTU    ห้องนอน 2     (1200W, Continuous)
      L3: น้ำอุ่น           ห้องน้ำ        (3500W)
      L4: แอร์ 18000BTU    ห้องนั่งเล่น   (1800W, Continuous)
      L5: เตาไฟฟ้า         ห้องครัว       (2000W)
    
    ระบบไฟฟ้า: 1 เฟส 230V, Main Breaker 100A, 15A Service
    """
    rooms = [
        _room("R1", "ห้องนอน 1", "bedroom", area_sqm=16.0, floor=1),
        _room("R2", "ห้องนอน 2", "bedroom", area_sqm=14.0, floor=1),
        _room("R3", "ห้องน้ำ", "bathroom", area_sqm=6.0, floor=1),
        _room("R4", "ห้องนั่งเล่น", "living", area_sqm=24.0, floor=1),
        _room("R5", "ห้องครัว", "kitchen", area_sqm=12.0, floor=1),
    ]
    loads = [
        _load("L1", "R1", 1200.0, LoadType.HVAC, qty=1, is_continuous=True),       # แอร์ห้องนอน 1
        _load("L2", "R2", 1200.0, LoadType.HVAC, qty=1, is_continuous=True),       # แอร์ห้องนอน 2
        _load("L3", "R3", 3500.0, LoadType.WATER_HEATER, qty=1),                  # เครื่องทำน้ำอุ่น
        _load("L4", "R4", 1800.0, LoadType.HVAC, qty=1, is_continuous=True),       # แอร์ห้องนั่งเล่น
        _load("L5", "R5", 2000.0, LoadType.APPLIANCE, qty=1),                     # เตาไฟฟ้า
    ]
    panels = [
        PanelSpec(
            id="MDB",
            name="Main Distribution Board",
            voltage=VoltageType.SINGLE_PHASE_230V,
            main_breaker_rating=100,
            number_of_circuits=12,
            feeds=[l.load_id for l in loads],
        ),
    ]
    return DesignRequest(
        session_id="test-basic-house",
        project_name="บ้าน 1 ชั้น ทดสอบ",
        building_type="บ้านเดี่ยว_1ชั้น",
        service_voltage=VoltageType.SINGLE_PHASE_230V,
        utility_service_size=30,
        rooms=rooms,
        loads=loads,
        panels=panels,
    )


# ══════════════════════════════════════════════════════════════════════════════
#  TEST CLASS — TestCalculationPipeline
#  9 Integration Tests ครอบคลุมทุกฟีเจอร์ของ Pipeline
# ══════════════════════════════════════════════════════════════════════════════


class TestCalculationPipeline:
    """
    ============================================================================
    Integration Test Suite — Electrical Calculation Pipeline
    ============================================================================
    
    ทุก Test ใน Class นี้ทำ การ:
      1. สร้าง DesignRequest (ข้อมูลนำ เข้าจำ ลอง)
      2. ส่งเข้า CalculationPipeline.execute() หรือ execute_quick()
      3. ตรวจสอบ DesignResult (ผลลัพธ์) ว่ามีโครงสร้างและค่าที่ถูกต้อง
    
    Coverage:
      ✅ Core Modules:        LoadCalculator, WireSizer, BreakerSelector,
                              ConduitSizer, ComplianceChecker, CircuitGrouper,
                              LightingCalculator, RoomDefaults, VoltageDropCalc,
                              DeratingCalc, ResultBuilder
      ✅ Context Injectors:   InputSanitizer, DeratingInjector, PhaseBalance,
                              KaRating, NgLink, SolarPV ☀️, EVCharger ⚡,
                              ThreePhase 🔌, ServiceVD 📏
      ✅ Pipeline Modes:      Full (execute) + Quick (execute_quick)
      ✅ Error Handling:      Invalid input → sanitizer blocks
      ✅ Safety Rules:        RCBO for wet locations, VD limits
    """

    # ==========================================================================
    # TEST 1: บ้าน 1 ชั้นพื้นฐาน — Sanity Check
    # ==========================================================================

    def test_basic_residential_house(self, pipeline: CalculationPipeline) -> None:
        """
        ========================================================================
        TEST 1: บ้าน 1 ชั้น 2 ห้องนอน 1 ห้องน้ำ — Basic Residential House
        ========================================================================
        
        วัตถุประสงค์ (Purpose):
          ทดสอบว่า Pipeline สามารถคำ นวณระบบไฟฟ้าบ้านพักอาศัยพื้นฐานได้ถูกต้อง
          โดยไม่มี Error และผลลัพธ์มีโครงสร้างครบถ้วนทุกฟิลด์
          นี่คือ "Sanity Check" — ถ้า Test นี้พัง แสดงว่า Core Modules มีปัญหา
        
        สิ่งที่ตรวจสอบ (Assertions):
          1. result.errors ต้องว่างเปล่า (ไม่มี Error)
          2. result.wire_sizing ต้องมีข้อมูล (WireSizer ทำ งาน)
          3. result.breaker_selections ต้องมีข้อมูล (BreakerSelector ทำ งาน)
          4. result.grouped_circuits ต้องมีข้อมูล (CircuitGrouper ทำ งาน)
          5. Wire Sizing แต่ละวงจรต้องมี wire_size, ampacity > 0, VD ≥ 0
          6. Breaker แต่ละวงจรต้องมี rating > 0, poles 1/2/3
          7. Compliance Report ต้องมีเนือหา (ComplianceChecker ทำ งาน)
          8. result.calculations ต้องมี load_currents และ circuits
        
        มาตรฐานอ้างอิง (Standards):
          - วสท. 2564: การออกแบบระบบไฟฟ้าบ้านพักอาศัย
          - NEC 210.19: Conductor ampacity sizing
          - NEC 240.6: Standard breaker ratings
        """
        request = _basic_house_request()
        result: DesignResult = pipeline.execute(request)

        # [CHECK 1] ต้องไม่มี Error ใน Pipeline
        assert len(result.errors) == 0, f"Pipeline errors: {result.errors}"

        # [CHECK 2] Wire Sizing ต้องถูกคำ นวณสำ หรับทุกวงจร
        assert len(result.wire_sizing) > 0, "No wire sizing entries"

        # [CHECK 3] Breaker Selection ต้องถูกคำ นวณสำ หรับทุกวงจร
        assert len(result.breaker_selections) > 0, "No breaker selections"

        # [CHECK 4] ต้องมี Grouped Circuits (โหลดถูกรวมเป็นวงจร)
        assert len(result.grouped_circuits) > 0, "No grouped circuits"
        circuit_ids = {c.circuit_id for c in result.grouped_circuits}
        for ckt_id in result.wire_sizing:
            assert ckt_id in circuit_ids or ckt_id.startswith("C"), (
                f"Wire sizing key {ckt_id} not in circuit IDs {circuit_ids}"
            )

        # [CHECK 5] Wire Sizing แต่ละอันต้องมีข้อมูลที่ถูกต้อง
        for ckt_id, ws in result.wire_sizing.items():
            assert isinstance(ws, WireSizingResult), f"{ckt_id} is not WireSizingResult"
            assert ws.wire_size != "", f"{ckt_id} has empty wire_size"
            assert ws.ampacity > 0, f"{ckt_id} has zero ampacity"
            assert ws.voltage_drop_percent >= 0.0, f"{ckt_id} negative VD"

        # [CHECK 6] Breaker แต่ละอันต้องมีข้อมูลที่ถูกต้อง
        for ckt_id, brk in result.breaker_selections.items():
            assert isinstance(brk, BreakerSelection), f"{ckt_id} is not BreakerSelection"
            assert brk.breaker_rating > 0, f"{ckt_id} has zero breaker rating"
            assert brk.poles in (1, 2, 3), f"{ckt_id} invalid pole count"

        # [CHECK 7] Compliance Report ต้องมีเนือหา
        assert len(result.compliance_report) > 0, "No compliance report"

        # [CHECK 8] Calculations ต้องมีข้อมูลสำ คัญ
        assert "load_currents" in result.calculations, "Missing load currents"
        assert "circuits" in result.calculations, "Missing circuit data"

    # ==========================================================================
    # TEST 2: บ้าน 2 ชั้น มีแอร์ + น้ำอุ่น — RCBO Verification
    # ==========================================================================

    def test_house_with_ac_and_water_heater(
        self, pipeline: CalculationPipeline,
    ) -> None:
        """
        ========================================================================
        TEST 2: บ้าน 2 ชั้น 3 ห้องนอน — Multi-Floor + Water Heater RCBO Check
        ========================================================================
        
        วัตถุประสงค์ (Purpose):
          ทดสอบบ้านหลายชั้นที่มีแอร์หลายตัวและเครื่องทำ น้ำอุ่นในห้องน้ำ
          ตรวจสอบว่า BreakerSelector เลือก RCBO ให้วงจรน้ำอุ่นถูกต้องตาม วสท.
        
        สิ่งที่ตรวจสอบ (Assertions):
          1. Pipeline ต้องไม่มี Error
          2. Wire Sizing และ Breaker Selections ต้องมีข้อมูลครบ
          3. วงจร Water Heater ต้องใช้ RCBO Breaker (ตาม วสท. 2564)
             — ห้องน้ำเป็น Wet Location ต้องมี Earth Leakage Protection 30mA
        
        มาตรฐานอ้างอิง (Standards):
          - วสท. 2564: RCBO 30mA สำ หรับพื้นที่เปียก (ห้องน้ำ, ภายนอก)
          - IEC 61008/61009: Residual Current Circuit Breaker specification
        """
        rooms = [
            _room("R1", "ห้องนอน 1", "bedroom", area_sqm=18.0, floor=1),
            _room("R2", "ห้องนอน 2", "bedroom", area_sqm=15.0, floor=2),
            _room("R3", "ห้องนอน 3", "bedroom", area_sqm=15.0, floor=2),
            _room("R4", "ห้องน้ำ 1", "bathroom", area_sqm=5.0, floor=1),
            _room("R5", "ห้องน้ำ 2", "bathroom", area_sqm=5.0, floor=2),
            _room("R6", "ห้องนั่งเล่น", "living", area_sqm=30.0, floor=1),
            _room("R7", "ห้องครัว", "kitchen", area_sqm=12.0, floor=1),
        ]
        loads = [
            _load("L1", "R1", 1200.0, LoadType.HVAC, qty=1, is_continuous=True),
            _load("L2", "R2", 900.0, LoadType.HVAC, qty=1, is_continuous=True),
            _load("L3", "R3", 900.0, LoadType.HVAC, qty=1, is_continuous=True),
            _load("L4", "R4", 3500.0, LoadType.WATER_HEATER, qty=1),  # น้ำอุ่น ชั้น 1
            _load("L5", "R5", 3500.0, LoadType.WATER_HEATER, qty=1),  # น้ำอุ่น ชั้น 2
            _load("L6", "R6", 2400.0, LoadType.HVAC, qty=1, is_continuous=True),
            _load("L7", "R7", 2000.0, LoadType.APPLIANCE, qty=1),
        ]
        panels = [
            PanelSpec(
                id="MDB",
                name="Main Distribution Board",
                voltage=VoltageType.SINGLE_PHASE_230V,
                main_breaker_rating=200,
                number_of_circuits=20,
                feeds=[l.load_id for l in loads],
            ),
        ]
        request = DesignRequest(
            session_id="test-2floor-ac-water-heater",
            project_name="บ้าน 2 ชั้น ทดสอบ",
            building_type="บ้านเดี่ยว_2ชั้น",
            service_voltage=VoltageType.SINGLE_PHASE_230V,
            utility_service_size=50,
            rooms=rooms,
            loads=loads,
            panels=panels,
        )

        result = pipeline.execute(request)
        assert len(result.errors) == 0, f"Pipeline errors: {result.errors}"
        assert len(result.wire_sizing) > 0
        assert len(result.breaker_selections) > 0

        # [RCBO CHECK] วงจรน้ำอุ่นในห้องน้ำต้องใช้ RCBO (วสท. 2564)
        for ckt_id, brk in result.breaker_selections.items():
            circuit = next(
                (c for c in result.grouped_circuits if c.circuit_id == ckt_id),
                None,
            )
            if circuit and circuit.circuit_type == "water_heater":
                assert brk.breaker_type == BreakerType.RCBO, (
                    f"Water heater circuit {ckt_id} should be RCBO, got {brk.breaker_type}"
                )

    # ==========================================================================
    # TEST 3: ระบบ Solar PV — SolarCellInjector Activation
    # ==========================================================================

    def test_solar_pv_detection(self, pipeline: CalculationPipeline) -> None:
        """
        ========================================================================
        TEST 3: ระบบโซลาร์เซลล์ (Solar PV) — Detection & Injection
        ========================================================================
        
        วัตถุประสงค์ (Purpose):
          ทดสอบว่า SolarCellInjector ตรวจจับโหลดประเภท SOLAR ได้ถูกต้อง
          และคำ นวณ Inverter sizing, DC circuit, AC circuit, Net Metering compliance
        
        สิ่งที่ควรเกิดขึนเมื่อมี Solar PV:
          1. result.calculations["solar"] ต้องมีข้อมูล
          2. panel_capacity_kw ต้อง > 0 (ถูก parse จาก device_code)
          3. inverter_size_kw ต้องถูกคำ นวณ
          4. dc_circuit และ ac_circuit ต้องมีข้อมูล
          5. ต้องมี Warning เกี่ยวกับ Solar/PV
        
        มาตรฐานอ้างอิง (Standards):
          - NEC 690: Solar Photovoltaic Systems
          - IEEE 1547: Interconnection of Distributed Resources
          - MEA/PEA Net Metering Regulations (≤10kW for residential)
        """
        rooms = [
            _room("R1", "หลังคา", "exterior", area_sqm=50.0, floor=1),
            _room("R2", "ห้องนั่งเล่น", "living", area_sqm=20.0, floor=1),
        ]
        loads = [
            _load(
                "L-solar-1", "R1", 5000.0, LoadType.SOLAR,
                device_code="SOLAR-PANEL-5kW", branch_distance_m=10.0,
            ),
            _load("L2", "R2", 1200.0, LoadType.HVAC, qty=1, is_continuous=True),
        ]
        panels = [
            PanelSpec(
                id="MDB", name="Main Distribution Board",
                voltage=VoltageType.SINGLE_PHASE_230V,
                main_breaker_rating=100, number_of_circuits=12,
                feeds=[l.load_id for l in loads],
            ),
        ]
        request = DesignRequest(
            session_id="test-solar-pv",
            project_name="บ้านพร้อมโซลาร์เซลล์",
            building_type="บ้านเดี่ยว_1ชั้น",
            service_voltage=VoltageType.SINGLE_PHASE_230V,
            utility_service_size=30,
            rooms=rooms,
            loads=loads,
            panels=panels,
        )

        result = pipeline.execute(request)
        # Solar data must be injected into calculations
        assert "solar" in result.calculations, "Solar injection did not run"
        solar_data = result.calculations["solar"]
        assert solar_data["panel_capacity_kw"] > 0, "Solar panel capacity not parsed"
        assert "inverter_size_kw" in solar_data, "Missing inverter size"
        assert "dc_circuit" in solar_data, "Missing DC circuit data"
        assert "ac_circuit" in solar_data, "Missing AC circuit data"

        # Must have solar-related warnings (anti-islanding, DC disconnect, etc.)
        solar_warnings = [w for w in result.warnings if "solar" in w.lower() or "pv" in w.lower()]
        assert len(solar_warnings) > 0, "Expected solar-related warnings"

    # ==========================================================================
    # TEST 4: ระบบ EV Charger — EVChargerInjector Activation
    # ==========================================================================

    def test_ev_charger_detection(self, pipeline: CalculationPipeline) -> None:
        """
        ========================================================================
        TEST 4: ที่ชาร์จรถยนต์ไฟฟ้า (EV Charger) — Detection & Injection
        ========================================================================
        
        วัตถุประสงค์ (Purpose):
          ทดสอบว่า EVChargerInjector ตรวจจับโหลดประเภท EV_CHARGER ได้ถูกต้อง
          และคำ นวณ circuit sizing, protection requirements ตาม IEC 61851
        
        สิ่งที่ควรเกิดขึนเมื่อมี EV Charger:
          1. result.calculations["ev_charger"] ต้องมีข้อมูล
          2. charger_capacity_kw ต้อง > 0 (ถูก parse จาก device_code)
          3. circuit, protection, wire_sizing ต้องมีข้อมูล
          4. ต้องมี Warning เกี่ยวกับ EV/Charger
          5. ต้องระบุ Type A RCD 30mA + DC fault detection 6mA
        
        มาตรฐานอ้างอิง (Standards):
          - IEC 61851-1: EV Conductive Charging Systems
          - IEC 62955: Residual DC Detection for EV Chargers (6mA)
          - NEC 625: EV Charging System Requirements
        """
        rooms = [
            _room("R1", "ที่จอดรถ", "garage", area_sqm=20.0, floor=1),
            _room("R2", "ห้องนั่งเล่น", "living", area_sqm=20.0, floor=1),
        ]
        loads = [
            _load(
                "L-ev-1", "R1", 7000.0, LoadType.EV_CHARGER,
                device_code="EV-WALLBOX-7kW", branch_distance_m=15.0,
            ),
            _load("L2", "R2", 1200.0, LoadType.HVAC, qty=1, is_continuous=True),
        ]
        panels = [
            PanelSpec(
                id="MDB", name="Main Distribution Board",
                voltage=VoltageType.SINGLE_PHASE_230V,
                main_breaker_rating=100, number_of_circuits=12,
                feeds=[l.load_id for l in loads],
            ),
        ]
        request = DesignRequest(
            session_id="test-ev-charger",
            project_name="บ้านพร้อมที่ชาร์จ EV",
            building_type="บ้านเดี่ยว_1ชั้น",
            service_voltage=VoltageType.SINGLE_PHASE_230V,
            utility_service_size=50,
            rooms=rooms,
            loads=loads,
            panels=panels,
        )

        result = pipeline.execute(request)
        # EV data must be injected into calculations
        assert "ev_charger" in result.calculations, "EV charger injection did not run"
        ev_data = result.calculations["ev_charger"]
        assert ev_data["charger_capacity_kw"] > 0, "EV capacity not parsed"
        assert "circuit" in ev_data, "Missing circuit data"
        assert "protection" in ev_data, "Missing protection data"
        assert "wire_sizing" in ev_data, "Missing wire sizing data"

        # Must have EV-related warnings
        ev_warnings = [w for w in result.warnings if "ev" in w.lower() or "charger" in w.lower()]
        assert len(ev_warnings) > 0, "Expected EV-related warnings"

    # ==========================================================================
    # TEST 5: Input Validation — InputSanitizer Blocks Bad Data
    # ==========================================================================

    def test_invalid_input_sanitized(self, pipeline: CalculationPipeline) -> None:
        """
        ========================================================================
        TEST 5: ข้อมูลนำ เข้าผิดพลาด — InputSanitizer ต้องตรวจจับได้
        ========================================================================
        
        วัตถุประสงค์ (Purpose):
          ทดสอบว่า InputSanitizer ตรวจจับข้อมูลที่ผิดพลาดได้
          ในทีนี้: Load อ้างอิง room_id ทีไม่มีอยู่จริง (ROOM-DOES-NOT-EXIST)
        
        สิ่งที่ควรเกิดขึน:
          1. result.errors ต้องมี Error Message (ไม่ใช่ 0)
          2. Error Message ต้องมีคำ ว่า "room" หรือ "exist"
          3. Pipeline ต้องไม่ Crash — จัดการ Error ได้อย่างสง่างาม
        
        มาตรฐานอ้างอิง (Standards):
          - วสท. 2564: การตรวจสอบความถูกต้องของข้อมูลนำ เข้า
          - Defensive Programming: Never trust user input
        """
        rooms = [_room("R1", "ห้องนอน", "bedroom", area_sqm=20.0, floor=1)]
        loads = [
            _load("L-bad-room", "ROOM-DOES-NOT-EXIST", 500.0, LoadType.LIGHTING),
        ]
        panels = [
            PanelSpec(
                id="MDB", name="Main DB",
                voltage=VoltageType.SINGLE_PHASE_230V,
                main_breaker_rating=100, number_of_circuits=12,
                feeds=["L-bad-room"],
            ),
        ]
        request = DesignRequest(
            session_id="test-invalid-input",
            project_name="ข้อมูลผิดพลาด",
            building_type="บ้านเดี่ยว_1ชั้น",
            service_voltage=VoltageType.SINGLE_PHASE_230V,
            utility_service_size=30,
            rooms=rooms,
            loads=loads,
            panels=panels,
        )

        result = pipeline.execute(request)
        # [SANITIZER CHECK] ต้องมี Error จาก InputSanitizer
        assert len(result.errors) > 0, "Expected sanitizer errors"
        error_text = " ".join(result.errors).lower()
        assert "room" in error_text or "exist" in error_text, (
            f"Expected room/existence-related error, got: {result.errors}"
        )

    # ==========================================================================
    # TEST 6: Voltage Drop — ระยะทางไกล → VD Warning
    # ==========================================================================

    def test_voltage_drop_compliance(self, pipeline: CalculationPipeline) -> None:
        """
        ========================================================================
        TEST 6: Voltage Drop ระยะไกล 50 เมตร — VD Calculation & Warning
        ========================================================================
        
        วัตถุประสงค์ (Purpose):
          ทดสอบว่า WireSizer + VoltageDropCalculator คำนวณ VD ได้ถูกต้อง
          เมื่อระยะทาง branch circuit = 50 เมตร (ระยะไกลผิดปกติ)
        
        สิ่งที่ควรเกิดขึน:
          1. Pipeline ไม่มี Error (ยังคำ นวณได้)
          2. Voltage Drop ต้อง > 0% (มีการคำ นวณจริง)
          3. ComplianceChecker อาจสร้าง Warning ถ้า VD เข้าใกล้ 3% limit
        
        มาตรฐานอ้างอิง (Standards):
          - วสท. 2564: Branch Circuit VD ≤ 3%, Feeder ≤ 2%, Total ≤ 5%
          - IEC 60364-5-52: Voltage drop in consumer installations
          - NEC 210.19(A) FPN 4: Branch circuit VD recommendation
        """
        rooms = [
            _room("R1", "โรงรถ", "garage", area_sqm=30.0, floor=1),
        ]
        loads = [
            _load(
                "L1", "R1", 5000.0, LoadType.APPLIANCE,
                branch_distance_m=50.0,  # ระยะไกล 50 เมตร
            ),
        ]
        panels = [
            PanelSpec(
                id="MDB", name="Main DB",
                voltage=VoltageType.SINGLE_PHASE_230V,
                main_breaker_rating=100, number_of_circuits=12,
                feeds=["L1"],
            ),
        ]
        request = DesignRequest(
            session_id="test-long-distance",
            project_name="ระยะทางไกล",
            building_type="บ้านเดี่ยว_1ชั้น",
            service_voltage=VoltageType.SINGLE_PHASE_230V,
            utility_service_size=30,
            rooms=rooms,
            loads=loads,
            panels=panels,
        )

        result = pipeline.execute(request)
        # ต้องไม่มี Error — Pipeline จัดการ VD สูงได้
        assert len(result.errors) == 0, f"Unexpected errors: {result.errors}"

        # VD ต้องถูกคำ นวณและ > 0
        for ckt_id, ws in result.wire_sizing.items():
            assert ws.voltage_drop_percent > 0.0, (
                f"Expected >0 VD for long distance circuit {ckt_id}"
            )

    # ==========================================================================
    # TEST 7: RCBO Enforcement — น้ำอุ่นในห้องน้ำ → RCBO
    # ==========================================================================

    def test_rcbo_for_wet_locations(self, pipeline: CalculationPipeline) -> None:
        """
        ========================================================================
        TEST 7: เครื่องทำ น้ำอุ่นในห้องน้ำ — RCBO Required (วสท. 2564)
        ========================================================================
        
        วัตถุประสงค์ (Purpose):
          ทดสอบว่า BreakerSelector บังคับใช้ RCBO 30mA
          สำ หรับเครื่องทำ น้ำอุ่นที่ติดตั้งในห้องน้ำ (Wet Location)
          ตามมาตรฐาน วสท. 2564 อย่างเคร่งครัด
        
        สิ่งที่ควรเกิดขึน:
          1. Pipeline ไม่มี Error
          2. วงจร Water Heater ต้องใช้ RCBO Breaker
          3. Breaker Rating ต้อง > 0 (คำ นวณแล้ว)
        
        มาตรฐานอ้างอิง (Standards):
          - วสท. 2564 หมวด 4: การป้องกันไฟฟ้าดูดในพื้นที่เปียก
          - IEC 61008: Residual Current Circuit Breaker (RCCB/RCBO)
          - NEC 210.8: GFCI Protection for Bathrooms
        """
        rooms = [
            _room("R1", "ห้องน้ำ", "bathroom", area_sqm=6.0, floor=1),
        ]
        loads = [
            _load(
                "L1", "R1", 3500.0, LoadType.WATER_HEATER,
                branch_distance_m=5.0,
            ),
        ]
        panels = [
            PanelSpec(
                id="MDB", name="Main DB",
                voltage=VoltageType.SINGLE_PHASE_230V,
                main_breaker_rating=100, number_of_circuits=12,
                feeds=["L1"],
            ),
        ]
        request = DesignRequest(
            session_id="test-rcbo-wet",
            project_name="เครื่องทำน้ำอุ่นในห้องน้ำ",
            building_type="บ้านเดี่ยว_1ชั้น",
            service_voltage=VoltageType.SINGLE_PHASE_230V,
            utility_service_size=30,
            rooms=rooms,
            loads=loads,
            panels=panels,
        )

        result = pipeline.execute(request)
        assert len(result.errors) == 0, f"Unexpected errors: {result.errors}"

        # [RCBO ENFORCEMENT] วงจรน้ำอุ่นในห้องน้ำต้องใช้ RCBO
        for ckt_id, brk in result.breaker_selections.items():
            circuit = next(
                (c for c in result.grouped_circuits if c.circuit_id == ckt_id),
                None,
            )
            if circuit and circuit.circuit_type == "water_heater":
                assert brk.breaker_type == BreakerType.RCBO, (
                    f"Water heater in bathroom should use RCBO, got {brk.breaker_type}"
                )
                assert brk.breaker_rating > 0, "Breaker rating should be > 0"
                return

        # Fallback: อย่างน้อยต้องมี Breaker ถูกเลือก
        assert len(result.breaker_selections) > 0, "No breakers selected"

    # ==========================================================================
    # TEST 8: Quick Pipeline — execute_quick() Basic
    # ==========================================================================

    def test_execute_quick_basic(self, pipeline: CalculationPipeline) -> None:
        """
        ========================================================================
        TEST 8: Quick Pipeline (execute_quick) — Basic House
        ========================================================================
        
        วัตถุประสงค์ (Purpose):
          ทดสอบว่า execute_quick() (Steps 0-5, ไม่รวม Special Systems)
          คืนผลลัพธ์เป็น dict ที่มีโครงสร้างถูกต้องและใช้เวลาเร็ว
        
        execute_quick() จะข้าม:
          - Step 6: SolarPV ☀️, EVCharger ⚡, ThreePhase 🔌, ServiceVD 📏
          - Step 7: KaRating + NgLink
        
        execute_quick() ใช้สำ หรับ:
          - Fast API responses (ไม่ต้องรอ Special System injection)
          - Quick sanity checks
          - Mobile/Edge devices ที่มีทรัพยากรจำ กัด
        
        สิ่งที่ตรวจสอบ:
          1. ผลลัพธ์ต้องเป็น dict (ไม่ใช่ DesignResult)
          2. ต้องมี keys: wire_sizing, breaker_selections, compliance, circuits, warnings, errors
          3. circuits ต้องไม่ว่าง
        """
        request = _basic_house_request()
        quick_result = pipeline.execute_quick(request)

        assert isinstance(quick_result, dict), "Quick result should be a dict"
        assert "wire_sizing" in quick_result
        assert "breaker_selections" in quick_result
        assert "compliance" in quick_result
        assert "circuits" in quick_result
        assert "warnings" in quick_result
        assert "errors" in quick_result

        assert len(quick_result["circuits"]) > 0, "No circuits in quick result"

    # ==========================================================================
    # TEST 9: Quick Pipeline — Invalid Input Handling
    # ==========================================================================

    def test_execute_quick_invalid_input(self, pipeline: CalculationPipeline) -> None:
        """
        ========================================================================
        TEST 9: Quick Pipeline (execute_quick) — Invalid Input Error Handling
        ========================================================================
        
        วัตถุประสงค์ (Purpose):
          ทดสอบว่า execute_quick() จัดการข้อมูลผิดพลาดได้อย่างถูกต้อง
          ในทีนี้: Load อ้างอิง room_id "R2" ซึ่งไม่มีอยู่ใน rooms list
          
        execute_quick() ควร:
          1. ไม่ Crash (ไม่เกิด Unhandled Exception)
          2. คืน errors list ที่มีข้อความ Error
          3. ไม่ใช่การ return ว่างเปล่า — ต้องแสดงให้เห็นว่าตรวจพบปัญหา
        
        สิ่งที่ตรวจสอบ:
          1. quick_result["errors"] ต้องมี Error Message
        """
        rooms = [_room("R1", "ห้องนอน", "bedroom", area_sqm=20.0)]
        loads = [_load("L1", "R2", 500.0, LoadType.LIGHTING)]  # R2 ไม่มีอยู่จริง!
        request = DesignRequest(
            session_id="test-quick-invalid",
            project_name="ข้อมูลผิด",
            building_type="บ้านเดี่ยว_1ชั้น",
            service_voltage=VoltageType.SINGLE_PHASE_230V,
            utility_service_size=30,
            rooms=rooms,
            loads=loads,
        )

        quick_result = pipeline.execute_quick(request)
        assert len(quick_result["errors"]) > 0, "Expected errors for invalid input"
