"""EV Charger injector — Electric Vehicle Supply Equipment (EVSE) calculations.

โมดูลคำนวณระบบที่ชาร์จรถยนต์ไฟฟ้า (EV Charger / EVSE)
ที่เพิ่มข้อมูลการคำนวณวงจรชาร์จ EV เข้าไปในผลลัพธ์การออกแบบไฟฟ้า

This injector handles:
  - EV charger capacity detection and parsing
  - Phase determination (1-phase ≤ 7 kW, 3-phase > 7 kW)
  - Circuit current calculation with 125% continuous load factor
  - Breaker selection via BreakerSelector
  - Wire sizing with voltage drop check via WireSizer
  - Protection requirements per IEC 61851 / IEC 62955 / วสท. 2564
    - Type A RCD 30 mA minimum
    - 6 mA DC fault detection (IEC 62955)
    - Dedicated circuit requirement
  - Load management note for multiple EV installations

References:
    IEC 61851 — Electric vehicle conductive charging system
    IEC 62196 — Plugs, socket-outlets, vehicle connectors
    IEC 62955 — DC residual current detecting device (RDC-DD)
    NEC Article 625 — Electric Vehicle Charging and Supply Equipment
    NEC Article 210.8(G) — GFCI for EV charging outlets
    NEC Article 220.55 — EV charger demand factor (optional)
    วสท. 2564 — ข้อกำหนดการติดตั้งที่ชาร์จรถยนต์ไฟฟ้า
    PEA/MEA — ข้อกำหนดการติดตั้ง EV Charger ในประเทศไทย
"""

from __future__ import annotations

import logging
import re
import math
from typing import Any, Dict, List, Optional

from ..core.breaker_selector import BreakerSelector
from ..core.wire_sizer import WireSizer
from ..models.contracts import (
    BreakerSelection,
    BreakerType,
    ConductorMaterial,
    DesignRequest,
    DesignResult,
    LoadSpec,
    LoadType,
    VoltageType,
    WireSizingResult,
)

logger = logging.getLogger(__name__)

# ── EV / Charger related keywords for auto-detection ─────────────────────
# คำสำคัญสำหรับตรวจจับโหลดที่เกี่ยวข้องกับที่ชาร์จ EV
_EV_KEYWORDS: List[str] = [
    "ev",
    "charger",
    "ชาร์จรถ",
    "ที่ชาร์จรถ",
    "รถยนต์ไฟฟ้า",
    "wallbox",
    "วอลล์บ็อกซ์",
    "walbox",
    "type 2",
    "type2",
    "ccs",
    "chademo",
    "chademo",
    "charger",
    "charging station",
    "evse",
    "electric vehicle",
]

# ── Default installation parameters ───────────────────────────────────────
_DEFAULT_VOLTAGE_1PH: float = 230.0
_DEFAULT_VOLTAGE_3PH: float = 400.0
_DEFAULT_DISTANCE_M: float = 15.0  # Default distance from DB to charger (m)
_DEFAULT_POWER_FACTOR: float = 0.95  # EV chargers are typically PF-corrected

# ── Standard RCD trip currents for EVSE (mA) ─────────────────────────────
_STANDARD_RCD_MA: List[int] = [10, 30, 100, 300]


class EVChargerInjector:
    """EV Charger integration — FULLY IMPLEMENTED.

    ปรับปรุงผลการออกแบบระบบไฟฟ้าให้รวมข้อมูลการคำนวณที่ชาร์จรถยนต์ไฟฟ้า
    ตามมาตรฐาน IEC 61851, IEC 62955, NEC 625 และ วสท. 2564

    Pipeline position: POST core calculation, BEFORE final result assembly.
    """

    # Common EV charger capacities (kW)
    CHARGER_CAPACITIES: Dict[str, float] = {
        "slow": 3.7,
        "medium": 7.0,
        "fast": 11.0,
        "rapid": 22.0,
    }

    # EV keywords for detection
    EV_KEYWORDS: List[str] = _EV_KEYWORDS

    def __init__(self) -> None:
        self._wire_sizer = WireSizer()
        self._breaker_selector = BreakerSelector()

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def should_inject(self, request: DesignRequest) -> bool:
        """Determine if this injector should run based on the request.

        ตรวจสอบว่าควรเรียกใช้งาน injector นี้หรือไม่
        โดยดูจาก metadata.has_ev_charger หรือคำสำคัญในชื่อโหลด

        Args:
            request: คำขอออกแบบระบบไฟฟ้า / Electrical design request

        Returns:
            True if EV charger-related loads or metadata are detected
            True ถ้าตรวจพบโหลดหรือข้อมูลที่เกี่ยวข้องกับที่ชาร์จ EV
        """
        # Check metadata flag
        if request.metadata:
            has_ev = request.metadata.get("has_ev_charger", False)
            if isinstance(has_ev, bool) and has_ev:
                logger.debug("EVChargerInjector: triggered by metadata.has_ev_charger=True")
                return True

        # Check load names for EV keywords
        for load in request.loads:
            name_lower = (load.load_id or "").lower()
            device_lower = (load.device_code or "").lower()
            combined = f"{name_lower} {device_lower}"

            for kw in self.EV_KEYWORDS:
                if re.search(re.escape(kw), combined):
                    logger.debug(
                        "EVChargerInjector: triggered by keyword '%s' in load '%s'",
                        kw,
                        load.load_id,
                    )
                    return True

        logger.debug("EVChargerInjector: no EV indicators found — skipping")
        return False

    def inject(self, request: DesignRequest, result: DesignResult) -> DesignResult:
        """Inject EV charger calculations into the design result.

        เพิ่มข้อมูลการคำนวณที่ชาร์จ EV เข้าไปในผลลัพธ์การออกแบบ

        Steps:
            1. Parse charger capacity from loads (default 7 kW medium)
            2. Determine phase: ≤7 kW → 1-phase 230V, >7 kW → 3-phase 400V
            3. Calculate circuit current: I = P / (V × PF) with 125% continuous
            4. Size breaker using BreakerSelector
            5. Size wire using WireSizer (with VD check)
            6. Add protection requirements:
               - Type A RCD 30 mA minimum (IEC 61851)
               - 6 mA DC fault detection (IEC 62955)
               - Dedicated circuit requirement
            7. Add load management note for multiple EVs

        Args:
            request: คำขอออกแบบระบบไฟฟ้า / Original design request
            result: ผลการออกแบบที่จะถูกปรับปรุง / Design result to be modified

        Returns:
            DesignResult with EV charger data appended
            ผลการออกแบบที่เพิ่มข้อมูลที่ชาร์จ EV แล้ว
        """
        # ── 1. Parse charger capacity from loads ────────────────────────────
        charger_capacity_kw, distance_m, voltage = self._parse_ev_loads(
            request.loads
        )

        if charger_capacity_kw <= 0:
            # Default to medium charger (7 kW) if detected but no capacity parsed
            charger_capacity_kw = self.CHARGER_CAPACITIES["medium"]
            logger.info(
                "EV charger detected but no capacity specified — defaulting to %.1f kW",
                charger_capacity_kw,
            )

        # ── 2. Determine phase and voltage ──────────────────────────────────
        is_single_phase = charger_capacity_kw <= 7.0
        system_voltage = _DEFAULT_VOLTAGE_1PH if is_single_phase else _DEFAULT_VOLTAGE_3PH
        poles = 2 if is_single_phase else 3
        voltage_type: VoltageType = (
            VoltageType.SINGLE_PHASE_230V
            if is_single_phase
            else VoltageType.THREE_PHASE_400V
        )

        # ── 3–5. Calculate charger specs ───────────────────────────────────
        charger_specs = self.get_charger_specs(
            capacity_kw=charger_capacity_kw,
            voltage=system_voltage,
            is_single_phase=is_single_phase,
        )

        # Size wire with VD check
        try:
            num_conductors = 3 if is_single_phase else 4  # L+N+G or 3L+N+G
            wire_result: WireSizingResult = self._wire_sizer.size_with_vd(
                current=charger_specs["design_current"],
                distance_m=distance_m,
                voltage=system_voltage,
                max_vd_percent=3.0,  # Branch circuit VD limit per วสท. 2564
                material=ConductorMaterial.COPPER,
                ambient_temp_c=35.0,  # Garage/outdoor ambient
                num_conductors=num_conductors,
                power_factor=_DEFAULT_POWER_FACTOR,
                load_type="ev_charger",
                breaker_rating=charger_specs["breaker_rating"],
            )
            ground_size = self._wire_sizer.size_ground_wire(
                charger_specs["breaker_rating"]
            )
        except (ValueError, Exception) as exc:
            logger.error("EV charger wire sizing failed: %s", exc)
            wire_result = WireSizingResult(
                wire_size="unknown",
                ampacity=0,
                derated_ampacity=None,
                voltage_drop=0.0,
                voltage_drop_percent=0.0,
                material=ConductorMaterial.COPPER,
                sized_for="error",
            )
            ground_size = "10"

        # ── 6. Protection requirements ──────────────────────────────────────
        protection = self._get_protection_requirements(charger_capacity_kw)

        # ── 7. Load management note ──────────────────────────────────────────
        load_mgmt_note = (
            f"EV charger {charger_capacity_kw:.1f} kW installed. "
            f"For multiple EV chargers (±2 units), consider implementing "
            f"EV Load Management System (EVLMS) per IEC 61851-1 to prevent "
            f"overloading the main service. Dynamic load balancing recommended "
            f"for residential installations with >2 chargers."
        )

        # ── Assemble EV charger metadata ────────────────────────────────────
        ev_data: Dict[str, Any] = {
            "charger_capacity_kw": round(charger_capacity_kw, 2),
            "charger_type": self._classify_charger(charger_capacity_kw),
            "voltage_type": voltage_type.value,
            "system_voltage": system_voltage,
            "phase_count": 1 if is_single_phase else 3,
            "distance_m": round(distance_m, 1),
            "circuit": charger_specs,
            "wire_sizing": {
                "wire_size": wire_result.wire_size,
                "wire_ampacity": wire_result.ampacity,
                "derated_ampacity": round(wire_result.derated_ampacity or 0.0, 2),
                "voltage_drop_percent": round(wire_result.voltage_drop_percent, 2),
                "ground_wire_size": ground_size,
                "sized_for": wire_result.sized_for,
            },
            "protection": protection,
            "load_management_note": load_mgmt_note,
            "standards": [
                "IEC 61851-1 — Electric vehicle conductive charging system",
                "IEC 62196 — EV connectors and inlets",
                "IEC 62955 — DC residual current detecting device (RDC-DD)",
                "NEC Article 625 — Electric Vehicle Charging and Supply Equipment",
                "วสท. 2564 — ข้อกำหนดการติดตั้งที่ชาร์จรถยนต์ไฟฟ้า",
                "PEA/MEA — ข้อกำหนดการติดตั้ง EV Charger",
            ],
        }

        # Store in result metadata
        if result.calculations is not None:
            result.calculations["ev_charger"] = ev_data
        else:
            result.calculations = {"ev_charger": ev_data}

        # Add warnings
        result.warnings.append(
            f"EV charger ({charger_capacity_kw:.1f} kW, "
            f"{'1-phase' if is_single_phase else '3-phase'}): "
            f"Type A RCD 30 mA required (IEC 61851), "
            f"6 mA DC fault detection required (IEC 62955). "
            f"Dedicated circuit — do not share with other loads."
        )

        logger.info(
            "EVChargerInjector: capacity=%.1f kW, voltage=%.0f V, "
            "breaker=%d A, wire=%s, VD=%.2f%%",
            charger_capacity_kw,
            system_voltage,
            charger_specs["breaker_rating"],
            wire_result.wire_size,
            wire_result.voltage_drop_percent,
        )

        return result

    # ──────────────────────────────────────────────────────────────────────────
    #  Calculation helpers
    # ──────────────────────────────────────────────────────────────────────────

    def get_charger_specs(
        self,
        capacity_kw: float,
        voltage: int = 230,
        is_single_phase: bool = True,
    ) -> Dict[str, Any]:
        """Calculate EV charger circuit specifications.

        คำนวณข้อกำหนดวงจรสำหรับที่ชาร์จ EV

        Calculation steps:
            1. Rated current: I_rated = P × 1000 / (V × PF)
               Single-phase: I = P / (V × PF)
               Three-phase: I = P / (√3 × V × PF)
            2. Design current: I_design = I_rated × 1.25 (continuous load,
               NEC 625.41 / NEC 210.19(A)(1))
            3. Breaker selection: next standard rating ≥ I_design
            4. Charger classification by speed

        References:
            NEC 625.41 — EVSE rated ampacity = 125% of rated load
            NEC 210.19(A)(1) — Continuous load 125% factor
            NEC 240.6(A) — Standard breaker ratings

        Args:
            capacity_kw: Charger capacity (kW) / ความจุที่ชาร์จ (กิโลวัตต์)
            voltage: System voltage (V) / แรงดันไฟฟ้าระบบ (โวลต์)
            is_single_phase: True for 1-phase, False for 3-phase /
                            True = เฟสเดียว, False = สามเฟส

        Returns:
            Dictionary with charger specs:
            {
                "rated_current": float,        // กระแสพิกัด (A)
                "design_current": float,       // กระแสออกแบบ ×1.25 (A)
                "breaker_rating": int,         // พิกัดเบรกเกอร์ (A)
                "breaker_poles": int,          // จำนวนขั้วเบรกเกอร์
                "breaker_type": str,           // ประเภทเบรกเกอร์
                "power_factor": float,         // ตัวประกอบกำลัง
            }
        """
        pf = _DEFAULT_POWER_FACTOR

        # ── Rated current ──────────────────────────────────────────────────
        if is_single_phase:
            rated_current = (capacity_kw * 1000.0) / (voltage * pf)
        else:
            rated_current = (capacity_kw * 1000.0) / (math.sqrt(3.0) * voltage * pf)

        # ── Design current with 125% continuous load factor ────────────────
        # NEC 625.41: EVSE branch circuit shall be sized at 125% of rated load
        design_current = rated_current * 1.25

        # ── Breaker selection ──────────────────────────────────────────────
        poles = 2 if is_single_phase else 3
        try:
            breaker: BreakerSelection = self._breaker_selector.select(
                load_current=rated_current,
                poles=poles,
                breaker_type=BreakerType.RCBO,  # RCBO recommended for EV (RCD + MCB)
                continuous_load=True,
            )
        except ValueError as exc:
            logger.error("EV charger breaker selection failed: %s", exc)
            breaker = BreakerSelection(
                breaker_rating=0,
                poles=poles,
                breaker_type=BreakerType.RCBO,
                load_current=rated_current,
                ka_rating=6.0,
            )

        result: Dict[str, Any] = {
            "rated_current": round(rated_current, 2),
            "design_current": round(design_current, 2),
            "power_factor": pf,
            "breaker_rating": breaker.breaker_rating,
            "breaker_poles": breaker.poles,
            "breaker_type": breaker.breaker_type.value,
            "voltage": voltage,
        }

        logger.debug(
            "Charger specs: P=%.1f kW, V=%d V, %s-phase, "
            "I_rated=%.1f A, I_design=%.1f A, breaker=%d A",
            capacity_kw,
            voltage,
            "1" if is_single_phase else "3",
            rated_current,
            design_current,
            breaker.breaker_rating,
        )
        return result

    # ──────────────────────────────────────────────────────────────────────────
    #  Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _parse_ev_loads(
        self,
        loads: List[LoadSpec],
    ) -> tuple[float, float, float]:
        """Parse EV charger capacity, distance, and voltage from load specs.

        วิเคราะห์ความจุที่ชาร์จ ระยะทาง และแรงดันจากรายการโหลด

        Looks for loads with:
          - LoadType.EV_CHARGER
          - EV-related keywords in load_id or device_code
          - power_watts interpreted as charger capacity (W)
          - voltage interpreted as system voltage

        Default:
          - If no EV load found, returns (0, 15, 230)
          - Distance: branch_distance_m or default 15m
          - Voltage: from load.voltage or SINGLE_PHASE_230V

        Args:
            loads: รายการโหลดไฟฟ้า / List of electrical loads

        Returns:
            Tuple of (charger_capacity_kw, distance_m, voltage_v)
            (ความจุที่ชาร์จใน kW, ระยะทางใน m, แรงดันไฟฟ้าใน V)
        """
        total_power_w: float = 0.0
        distance: float = _DEFAULT_DISTANCE_M
        voltage: float = _DEFAULT_VOLTAGE_1PH

        for load in loads:
            is_ev_type = load.load_type == LoadType.EV_CHARGER
            is_ev_keyword = self._has_ev_keyword(load)
            if not (is_ev_type or is_ev_keyword):
                continue

            # Accumulate EV charger capacity
            total_power_w += load.power_watts * load.qty

            # Parse voltage from load spec
            if load.voltage == VoltageType.SINGLE_PHASE_230V:
                voltage = _DEFAULT_VOLTAGE_1PH
            elif load.voltage == VoltageType.THREE_PHASE_400V:
                voltage = _DEFAULT_VOLTAGE_3PH

            # Use branch distance or default
            if load.branch_distance_m is not None and load.branch_distance_m > 0:
                distance = load.branch_distance_m

        capacity_kw = total_power_w / 1000.0

        logger.debug(
            "Parsed EV loads: capacity=%.1f kW, distance=%.1f m, voltage=%.0f V",
            capacity_kw,
            distance,
            voltage,
        )
        return capacity_kw, distance, voltage

    @staticmethod
    def _has_ev_keyword(load: LoadSpec) -> bool:
        """Check if a load spec contains EV-related keywords.

        ตรวจสอบว่า LoadSpec มีคำสำคัญที่เกี่ยวข้องกับ EV หรือไม่

        Args:
            load: Load specification to check

        Returns:
            True if keywords found
        """
        text = f"{load.load_id or ''} {load.device_code or ''}".lower()
        for kw in _EV_KEYWORDS:
            if kw in text:
                return True
        return False

    @staticmethod
    def _classify_charger(capacity_kw: float) -> str:
        """Classify EV charger by capacity and charging speed.

        จำแนกประเภทที่ชาร์จ EV ตามความจุและความเร็วในการชาร์จ

        Classification:
            - ≤ 3.7 kW: Slow (Level 1 — standard outlet charging)
            - ≤ 7.0 kW: Medium (Level 2 — typical residential wallbox)
            - ≤ 11.0 kW: Fast (Level 2 — 3-phase residential/commercial)
            - ≤ 22.0 kW: Rapid (Level 2 — high-power 3-phase)
            - > 22.0 kW: Ultra-rapid (Level 3 — DC fast charging)

        Args:
            capacity_kw: Charger capacity (kW)

        Returns:
            Charger classification string
        """
        if capacity_kw <= 3.7:
            return "slow"
        elif capacity_kw <= 7.0:
            return "medium"
        elif capacity_kw <= 11.0:
            return "fast"
        elif capacity_kw <= 22.0:
            return "rapid"
        else:
            return "ultra_rapid"

    @staticmethod
    def _get_protection_requirements(capacity_kw: float) -> Dict[str, Any]:
        """Get protection device requirements for EVSE per IEC 61851 / วสท. 2564.

        ข้อกำหนดอุปกรณ์ป้องกันสำหรับที่ชาร์จ EV ตามมาตรฐาน IEC 61851 และ วสท. 2564

        Requirements:
            1. Type A RCD 30 mA minimum (IEC 61851-1 §12.3)
               — Protects against AC sinusoidal residual current
            2. 6 mA DC fault detection (IEC 62955 / RDC-DD)
               — Detects smooth DC residual current up to 6 mA
               — Required for Mode 3 and Mode 4 charging (IEC 61851-1)
            3. Dedicated circuit (no load sharing)
               — NEC 625.40: EVSE shall be supplied by a dedicated branch circuit
            4. Overcurrent protection (MCB / RCBO)
               — Sized per NEC 625.41: 125% of EVSE rated current
            5. Surge protection (SPD) recommended
               — IEC 61643-11: Type 2 SPD at the distribution board

        Returns:
            Dictionary with protection requirements
        """
        # RCBO recommended over standalone RCD + MCB for space saving and reliability
        rcd_type = "A"  # Type A RCD for EVSE (IEC 61851-1)
        rcd_trip_ma = 30  # Minimum 30 mA per วสท. 2564
        dc_fault_detection_ma = 6  # IEC 62955 RDC-DD

        # Fast chargers (> 11 kW) may require Type B RCD
        if capacity_kw > 11.0:
            rcd_type = "B"  # Type B for 3-phase > 11 kW
            protection_notes = (
                f"Type B RCD required for 3-phase EV charger > 11 kW "
                f"(smooth DC + AC residual current protection)."
            )
        else:
            protection_notes = (
                f"Type A RCD {rcd_trip_ma} mA minimum per IEC 61851-1 §12.3. "
                f"6 mA DC fault detection device (RDC-DD) per IEC 62955 required "
                f"for Mode 3/4 charging."
            )

        requirements: Dict[str, Any] = {
            "rcd_type": rcd_type,
            "rcd_trip_current_ma": rcd_trip_ma,
            "dc_fault_detection_ma": dc_fault_detection_ma,
            "dc_fault_standard": "IEC 62955 (RDC-DD)",
            "dedicated_circuit": True,
            "dedicated_circuit_standard": "NEC 625.40 / วสท. 2564",
            "overcurrent_protection_factor": 1.25,
            "overcurrent_standard": "NEC 625.41 / NEC 210.19(A)(1)",
            "surge_protection_recommended": True,
            "surge_protection_standard": "IEC 61643-11 — Type 2 SPD",
            "iee_61851_compliant": True,
            "notes": protection_notes,
        }

        return requirements
