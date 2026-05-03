"""Solar PV system injector — Solar Cell integration calculations.

โมดูลคำนวณระบบผลิตไฟฟ้าพลังงานแสงอาทิตย์แบบเชื่อมต่อโครงข่าย (Grid-tie PV System)
ที่เพิ่มข้อมูลการคำนวณ PV เข้าไปในผลลัพธ์การออกแบบไฟฟ้า

This injector handles:
  - Solar panel capacity detection and parsing
  - Inverter sizing with oversizing ratio (วสท. solar PV standards)
  - DC circuit wire sizing with ×1.25 safety factor (NEC 690)
  - AC circuit breaker and wire sizing
  - Net metering compliance check (MEA/PEA ≤ 10 kW residential)
  - Anti-islanding, DC disconnect, and PV frame grounding requirements

References:
    NEC Article 690 — Solar Photovoltaic Systems
    NEC Article 705 — Interconnected Electric Power Production Sources
    IEC 60364-7-712 — Solar photovoltaic (PV) power supply systems
    วสท. 2564 หมวด 8 — ระบบผลิตไฟฟ้าพลังงานแสงอาทิตย์
    MEA/PEA — ข้อกำหนดการเชื่อมต่อระบบผลิตไฟฟ้าขนาดเล็กสำหรับที่อยู่อาศัย
    IEEE 1547 — Standard for Interconnection and Interoperability of DER
"""

from __future__ import annotations

import logging
import re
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

# ── DC system voltages commonly used in residential PV (Volts) ────────────
# แรงดันไฟฟ้ากระแสตรงที่ใช้ในระบบโซลาร์เซลล์ที่อยู่อาศัย
_DEFAULT_PANEL_VOLTAGE: float = 48.0  # Common residential DC bus voltage
_DEFAULT_STRING_VOLTAGE: float = 600.0  # Max string voltage for residential

# ── Solar / PV related keywords for auto-detection ────────────────────────
# คำสำคัญสำหรับตรวจจับโหลดที่เกี่ยวข้องกับระบบโซลาร์เซลล์
_SOLAR_KEYWORDS: List[str] = [
    "solar",
    "pv",
    "โซลาร์",
    "แผงโซล่า",
    "แผงโซลาร์",
    "inverter",
    "อินเวอร์เตอร์",
    "อินเวอร์เตอร",
    "solarcell",
    "solar cell",
    "photovoltaic",
    "panel",
    "แผง",
    "string",
    "combiner",
    "combiner box",
    "combiner box",
]

# ── Standard DC wire sizes for PV (THW / PV wire, 90°C rated) ────────────
# ขนาดสาย DC มาตรฐานสำหรับระบบ PV


class SolarCellInjector:
    """Solar PV system integration — FULLY IMPLEMENTED.

    ปรับปรุงผลการออกแบบระบบไฟฟ้าให้รวมข้อมูลการคำนวณระบบโซลาร์เซลล์
    ตามมาตรฐาน วสท. 2564 หมวด 8 และ NEC Article 690

    Pipeline position: POST core calculation, BEFORE final result assembly.
    """

    # Common residential solar sizes in Thailand (kW)
    COMMON_SIZES_KW: List[float] = [3.0, 5.0, 7.0, 10.0, 15.0, 20.0]

    # MEA/PEA net metering limit for residential (kW)
    NET_METERING_LIMIT_KW: float = 10.0

    # วสท. solar standards
    INVERTER_OVERSIZE_RATIO: float = 1.2  # Inverter can be 1.2× panel for clipping
    DC_SAFETY_FACTOR: float = 1.25  # Isc × 1.25 for DC circuit sizing
    DC_VD_LIMIT_PERCENT: float = 2.0  # DC voltage drop limit (stricter than AC)

    def __init__(self) -> None:
        self._wire_sizer = WireSizer()
        self._breaker_selector = BreakerSelector()

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def should_inject(self, request: DesignRequest) -> bool:
        """Determine if this injector should run based on the request.

        ตรวจสอบว่าควรเรียกใช้งาน injector นี้หรือไม่
        โดยดูจาก metadata.has_solar หรือคำสำคัญในชื่อโหลด

        Args:
            request: คำขอออกแบบระบบไฟฟ้า / Electrical design request

        Returns:
            True if solar-related loads or metadata are detected
            True ถ้าตรวจพบโหลดหรือข้อมูลที่เกี่ยวข้องกับโซลาร์เซลล์
        """
        # Check metadata flag
        if request.metadata:
            has_solar = request.metadata.get("has_solar", False)
            if isinstance(has_solar, bool) and has_solar:
                logger.debug("SolarCellInjector: triggered by metadata.has_solar=True")
                return True

        # Check load names for solar keywords
        for load in request.loads:
            name_lower = (load.load_id or "").lower()
            device_lower = (load.device_code or "").lower()
            combined = f"{name_lower} {device_lower}"

            for kw in _SOLAR_KEYWORDS:
                if re.search(re.escape(kw), combined):
                    logger.debug(
                        "SolarCellInjector: triggered by keyword '%s' in load '%s'",
                        kw,
                        load.load_id,
                    )
                    return True

        logger.debug("SolarCellInjector: no solar indicators found — skipping")
        return False

    def inject(self, request: DesignRequest, result: DesignResult) -> DesignResult:
        """Inject solar PV calculations into the design result.

        เพิ่มข้อมูลการคำนวณระบบโซลาร์เซลล์เข้าไปในผลลัพธ์การออกแบบ

        Steps:
            1. Parse solar capacity from loads
            2. Calculate inverter size: panel_capacity / INVERTER_OVERSIZE_RATIO
            3. Calculate DC circuit: current = panel_capacity_kW × 1000 / panel_voltage
               DC wire sizing with ×1.25 safety factor, VD < 2%
            4. Calculate AC circuit: inverter output → breaker sizing
            5. Check net metering compliance (MEA/PEA ≤ 10 kW)
            6. Add anti-islanding warning for grid-tie systems
            7. Add DC disconnect requirement
            8. Add grounding requirement for PV frames

        Args:
            request: คำขอออกแบบระบบไฟฟ้า / Original design request
            result: ผลการออกแบบที่จะถูกปรับปรุง / Design result to be modified

        Returns:
            DesignResult with solar data appended
            ผลการออกแบบที่เพิ่มข้อมูลโซลาร์เซลล์แล้ว
        """
        # ── 1. Parse solar capacity from loads ────────────────────────────────
        panel_capacity_kw, panel_voltage, distance_m = self._parse_solar_loads(
            request.loads
        )

        if panel_capacity_kw <= 0:
            logger.warning(
                "SolarCellInjector: triggered but no solar capacity parsed — "
                "check load specification"
            )
            result.warnings.append(
                "Solar PV indicator detected but no solar capacity found in loads. "
                "Please specify solar load with power_watts in kW."
            )
            return result

        # ── 2. Calculate inverter size ───────────────────────────────────────
        inverter_kw = self.calculate_inverter_size(panel_capacity_kw)

        # ── 3. Calculate DC circuit ──────────────────────────────────────────
        dc_circuit = self.calculate_dc_circuit(
            panel_capacity_kw=panel_capacity_kw,
            panel_voltage=panel_voltage,
            distance_m=distance_m,
        )

        # ── 4. Calculate AC circuit (inverter output → grid side) ────────────
        # Typically single-phase 230V for residential systems ≤ 10 kW
        ac_voltage: VoltageType = VoltageType.SINGLE_PHASE_230V
        if inverter_kw > 10.0:
            ac_voltage = VoltageType.THREE_PHASE_400V

        ac_circuit = self._calculate_ac_circuit(
            inverter_kw=inverter_kw,
            voltage=ac_voltage,
            distance_m=distance_m,
        )

        # ── 5. Check net metering compliance ────────────────────────────────
        net_metering = self.check_net_metering(inverter_kw)

        # ── 6–8. Warnings ──────────────────────────────────────────────────
        if net_metering.get("exceeds_limit", False):
            result.warnings.append(net_metering["message"])

        # Anti-islanding warning (NEC 705.12 / IEEE 1547)
        result.warnings.append(
            "Grid-tie PV system: Anti-islanding protection required per IEEE 1547. "
            "Inverter must have UL 1741 / IEC 62116 certified anti-islanding function."
        )

        # DC disconnect requirement (NEC 690.13 / วสท. 2564 หมวด 8)
        result.warnings.append(
            "DC disconnect required: A DC disconnect switch must be installed "
            "between PV array and inverter per NEC 690.13 / วสท. 2564 หมวด 8."
        )

        # PV frame grounding (NEC 690.43 / วสท. 2564)
        result.warnings.append(
            "PV module frames and mounting structure must be bonded to the "
            "equipment grounding conductor per NEC 690.43 / วสท. 2564."
        )

        # ── Assemble solar metadata ──────────────────────────────────────────
        solar_data: Dict[str, Any] = {
            "panel_capacity_kw": round(panel_capacity_kw, 2),
            "panel_voltage": panel_voltage,
            "inverter_size_kw": round(inverter_kw, 2),
            "dc_circuit": dc_circuit,
            "ac_circuit": ac_circuit,
            "net_metering": net_metering,
            "ac_voltage_type": ac_voltage.value,
            "standards": [
                "NEC 690 — Solar Photovoltaic Systems",
                "NEC 705 — Interconnected Power Production Sources",
                "IEEE 1547 — Interconnection of DER",
                "วสท. 2564 หมวด 8 — ระบบผลิตไฟฟ้าพลังงานแสงอาทิตย์",
                "MEA/PEA Net Metering — ระบบผลิตไฟฟ้าขนาดเล็ก",
            ],
        }

        # Store in result metadata
        if result.calculations is not None:
            result.calculations["solar"] = solar_data
        else:
            result.calculations = {"solar": solar_data}

        logger.info(
            "SolarCellInjector: panel=%.1f kW, inverter=%.1f kW, net_metering=%s",
            panel_capacity_kw,
            inverter_kw,
            "pass" if not net_metering.get("exceeds_limit", False) else "exceeds",
        )

        return result

    # ──────────────────────────────────────────────────────────────────────────
    #  Calculation helpers
    # ──────────────────────────────────────────────────────────────────────────

    def calculate_inverter_size(self, panel_capacity_kw: float) -> float:
        """Calculate required inverter size from panel capacity.

        คำนวณขนาดอินเวอร์เตอร์ที่ต้องการจากความจุแผง

        Formula:
            inverter_kW = panel_capacity_kW / INVERTER_OVERSIZE_RATIO

        The oversize ratio (1.2) allows the inverter to be smaller than the
        panel array, accepting some clipping during peak production —
        this is standard practice per วสท. 2564 and industry guidelines.

        The result is rounded to the nearest 0.5 kW for commercially
        available inverter sizes.

        Args:
            panel_capacity_kw: PV array capacity (kW) / ความจุแผงโซลาร์ (กิโลวัตต์)

        Returns:
            Inverter size (kW) rounded to nearest 0.5 kW
            ขนาดอินเวอร์เตอร์ (กิโลวัตต์) ปัดเป็น 0.5 kW
        """
        inverter_kw = panel_capacity_kw / self.INVERTER_OVERSIZE_RATIO

        # Round to nearest 0.5 kW
        rounded = round(inverter_kw * 2) / 2.0

        # Ensure minimum inverter size of 1.0 kW
        if rounded < 1.0:
            rounded = 1.0
            logger.debug(
                "Inverter size rounded up to minimum 1.0 kW "
                "(panel=%.1f kW, ratio=%.2f)",
                panel_capacity_kw,
                self.INVERTER_OVERSIZE_RATIO,
            )

        logger.debug(
            "Inverter sizing: panel=%.1f kW / ratio=%.2f → inverter=%.2f kW "
            "(rounded to nearest 0.5 kW: %.1f kW)",
            panel_capacity_kw,
            self.INVERTER_OVERSIZE_RATIO,
            inverter_kw,
            rounded,
        )
        return rounded

    def calculate_dc_circuit(
        self,
        panel_capacity_kw: float,
        panel_voltage: float,
        distance_m: float,
    ) -> Dict[str, Any]:
        """Calculate DC-side circuit parameters for a PV string.

        คำนวณวงจรฝั่ง DC สำหรับสตริงแผงโซลาร์เซลล์

        Calculation steps:
            1. String current: I_string = P / V (DC)
            2. Design current: I_design = I_string × DC_SAFETY_FACTOR (×1.25)
            3. DC wire sizing via WireSizer (VD check < DC_VD_LIMIT_PERCENT)
            4. DC conductor ampacity check at 90°C (PV wire rated)
            5. Ground wire sizing per NEC 690.45

        Args:
            panel_capacity_kw: PV array capacity (kW) / ความจุแผง (กิโลวัตต์)
            panel_voltage: DC system voltage (V) / แรงดันระบบ DC (โวลต์)
            distance_m: One-way DC conductor length (meters) /
                        ความยาวสาย DC ทางเดียว (เมตร)

        Returns:
            Dictionary with DC circuit parameters:
            {
                "string_current": float,      // กระแสสตริง (A)
                "design_current": float,      // กระแสออกแบบ ×1.25 (A)
                "wire_size": str,             // ขนาดสาย DC (AWG/kcmil)
                "wire_ampacity": int,         // พิกัดกระแสสาย (A)
                "voltage_drop_v": float,      // แรงดันตก (V)
                "voltage_drop_percent": float, // แรงดันตก (%)
                "ground_wire_size": str,      // ขนาดสายดิน (AWG/kcmil)
                "max_fuse_rating": float,      // พิกัดฟิวส์ DC สูงสุด (A)
            }
        """
        if panel_voltage <= 0:
            panel_voltage = _DEFAULT_PANEL_VOLTAGE
            logger.debug("DC voltage not specified, using default %.0f V", panel_voltage)

        # ── String current ────────────────────────────────────────────────
        string_current = (panel_capacity_kw * 1000.0) / panel_voltage

        # ── Design current with ×1.25 safety factor ────────────────────────
        # NEC 690.8(A)(1): PV source circuit current = Isc × 1.25
        # NEC 690.8(B)(1): Conductor ampacity = Isc × 1.25 × 1.25 = Isc × 1.56
        # But we use DC_SAFETY_FACTOR = 1.25 which accounts for the first 1.25.
        # The additional 1.25 for continuous operation is handled by WireSizer.
        design_current = string_current * self.DC_SAFETY_FACTOR

        # ── Wire sizing with VD check ──────────────────────────────────────
        # DC is treated as single-phase (2 conductors) for VD calculation
        voltage_type: VoltageType = VoltageType.SINGLE_PHASE_230V

        try:
            wire_result: WireSizingResult = self._wire_sizer.size_with_vd(
                current=design_current,
                distance_m=distance_m,
                voltage=panel_voltage,
                max_vd_percent=self.DC_VD_LIMIT_PERCENT,
                material=ConductorMaterial.COPPER,
                ambient_temp_c=40.0,  # PV array on rooftop (higher temp)
                num_conductors=2,     # DC circuit: 2 conductors (+ and -)
                power_factor=1.0,     # DC: PF = 1.0
                load_type="solar",
            )
        except ValueError as exc:
            logger.error("DC wire sizing failed for PV: %s", exc)
            wire_result = WireSizingResult(
                wire_size="unknown",
                ampacity=0,
                derated_ampacity=None,
                voltage_drop=0.0,
                voltage_drop_percent=0.0,
                material=ConductorMaterial.COPPER,
                sized_for="error",
            )

        # ── Ground wire per NEC 690.45 ──────────────────────────────────────
        # For DC circuits, the ground wire is sized per NEC 250.122
        # based on the overcurrent device rating.
        # Estimate: use worst-case string current for fuse sizing
        est_fuse = self._estimate_dc_fuse_rating(design_current)
        try:
            ground_size = self._wire_sizer.size_ground_wire(est_fuse)
        except (ValueError, KeyError):
            ground_size = "10"  # Default safe minimum

        result: Dict[str, Any] = {
            "string_current": round(string_current, 2),
            "design_current": round(design_current, 2),
            "wire_size": wire_result.wire_size,
            "wire_ampacity": wire_result.ampacity,
            "derated_ampacity": round(wire_result.derated_ampacity or 0.0, 2),
            "voltage_drop_v": round(wire_result.voltage_drop, 4),
            "voltage_drop_percent": round(wire_result.voltage_drop_percent, 2),
            "ground_wire_size": ground_size,
            "max_fuse_rating": est_fuse,
            "dc_voltage_v": panel_voltage,
            "safety_factor": self.DC_SAFETY_FACTOR,
        }

        logger.debug(
            "DC circuit: I_string=%.1f A, I_design=%.1f A, wire=%s, VD=%.2f%%",
            string_current,
            design_current,
            wire_result.wire_size,
            wire_result.voltage_drop_percent,
        )
        return result

    def check_net_metering(self, inverter_kw: float) -> Dict[str, Any]:
        """Check net metering compliance with MEA/PEA limits.

        ตรวจสอบการปฏิบัติตามข้อกำหนด Net Metering ของ MEA/PEA

        MEA/PEA residential net metering limit:
            - Maximum 10 kW inverter capacity for residential
            - Systems > 10 kW require special approval and commercial tariff
            - Single-phase connection limited to 5 kW (some areas)

        References:
            MEA — ข้อกำหนดการเชื่อมต่อระบบผลิตไฟฟ้าจากพลังงานแสงอาทิตย์
            PEA — ระเบียบการรับซื้อไฟฟ้าจากระบบโซลาร์เซลล์ขนาดเล็ก

        Args:
            inverter_kw: Inverter size (kW) / ขนาดอินเวอร์เตอร์ (กิโลวัตต์)

        Returns:
            Dictionary with net metering compliance:
            {
                "inverter_kw": float,           // ขนาดอินเวอร์เตอร์
                "limit_kw": float,              // ขีดจำกัด (kW)
                "exceeds_limit": bool,          // เกินขีดจำกัดหรือไม่
                "message": str,                 // คำอธิบาย
                "requires_approval": bool,      // ต้องขออนุญาตพิเศษ
            }
        """
        exceeds = inverter_kw > self.NET_METERING_LIMIT_KW

        if exceeds:
            message = (
                f"Inverter size {inverter_kw:.1f} kW exceeds MEA/PEA residential "
                f"net metering limit of {self.NET_METERING_LIMIT_KW:.0f} kW. "
                f"Special approval from MEA/PEA and commercial tariff may be required. "
                f"Consider reducing system size or applying for VSPP (Very Small Power Producer) "
                f"status per MEA/PEA regulations."
            )
            logger.warning(
                "Net metering limit exceeded: inverter=%.1f kW > limit=%.1f kW",
                inverter_kw,
                self.NET_METERING_LIMIT_KW,
            )
        else:
            message = (
                f"Inverter size {inverter_kw:.1f} kW within MEA/PEA residential "
                f"net metering limit of {self.NET_METERING_LIMIT_KW:.0f} kW. "
                f"Standard net metering application applies."
            )
            logger.info(
                "Net metering: inverter=%.1f kW within limit=%.1f kW",
                inverter_kw,
                self.NET_METERING_LIMIT_KW,
            )

        return {
            "inverter_kw": round(inverter_kw, 2),
            "limit_kw": self.NET_METERING_LIMIT_KW,
            "exceeds_limit": exceeds,
            "message": message,
            "requires_approval": exceeds,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    def _parse_solar_loads(
        self,
        loads: List[LoadSpec],
    ) -> tuple[float, float, float]:
        """Parse solar capacity, DC voltage, and distance from load specs.

        วิเคราะห์ความจุแผง แรงดัน DC และระยะทางจากรายการโหลด

        Looks for loads with:
          - LoadType.SOLAR
          - Solar-related keywords in load_id or device_code
          - power_watts interpreted as panel capacity (W)

        Defaults:
          - If no solar load found, returns (0, 48, 10)
          - DC voltage: parsed from load metadata or default 48V
          - Distance: parsed from branch_distance_m or default 10m

        Args:
            loads: รายการโหลดไฟฟ้า / List of electrical loads

        Returns:
            Tuple of (panel_capacity_kw, panel_voltage_dc, distance_m)
            (ความจุแผงใน kW, แรงดัน DC ใน V, ระยะทางใน m)
        """
        panel_capacity_w: float = 0.0
        dc_voltage: float = _DEFAULT_PANEL_VOLTAGE
        distance: float = 10.0  # Default 10m for rooftop to inverter

        for load in loads:
            is_solar_type = load.load_type == LoadType.SOLAR
            is_solar_keyword = self._has_solar_keyword(load)
            if not (is_solar_type or is_solar_keyword):
                continue

            # Accumulate solar capacity
            panel_capacity_w += load.power_watts * load.qty

            # Parse DC voltage from load metadata if available
            # (No metadata field on LoadSpec, so use device_code as fallback)
            if load.device_code and "vdc" in load.device_code.lower():
                try:
                    # Extract voltage from code like "PV-48VDC" or "48V"
                    v_match = re.search(r"(\d+)\s*v", load.device_code.lower())
                    if v_match:
                        dc_voltage = float(v_match.group(1))
                except (ValueError, AttributeError):
                    pass

            # Use branch distance or default
            if load.branch_distance_m is not None and load.branch_distance_m > 0:
                distance = load.branch_distance_m

        capacity_kw = panel_capacity_w / 1000.0

        logger.debug(
            "Parsed solar loads: capacity=%.1f kW, DC voltage=%.0f V, distance=%.1f m",
            capacity_kw,
            dc_voltage,
            distance,
        )
        return capacity_kw, dc_voltage, distance

    @staticmethod
    def _has_solar_keyword(load: LoadSpec) -> bool:
        """Check if a load spec contains solar-related keywords.

        ตรวจสอบว่า LoadSpec มีคำสำคัญที่เกี่ยวข้องกับโซลาร์เซลล์หรือไม่

        Args:
            load: Load specification to check

        Returns:
            True if keywords found
        """
        text = f"{load.load_id or ''} {load.device_code or ''}".lower()
        for kw in _SOLAR_KEYWORDS:
            if kw in text:
                return True
        return False

    def _calculate_ac_circuit(
        self,
        inverter_kw: float,
        voltage: VoltageType,
        distance_m: float,
    ) -> Dict[str, Any]:
        """Calculate AC-side circuit parameters for inverter output.

        คำนวณวงจรฝั่ง AC สำหรับเอาต์พุตอินเวอร์เตอร์

        Steps:
            1. Determine system voltage and phase count
            2. Calculate AC current: I = P / (V × PF) for 1-ph or P / (√3 × V × PF) for 3-ph
            3. Apply 125% continuous load factor (NEC 690.8(B)(1))
            4. Size breaker using BreakerSelector
            5. Size wire using WireSizer with VD check
            6. Apply minimum wire size per วสท. 2564

        Args:
            inverter_kw: Inverter output capacity (kW) / กำลังอินเวอร์เตอร์ (kW)
            voltage: AC voltage type / ประเภทแรงดัน AC
            distance_m: Distance to main panel (m) / ระยะทางถึงตู้ไฟฟ้าหลัก (m)

        Returns:
            Dictionary with AC circuit parameters:
            {
                "rated_current": float,      // กระแสพิกัด (A)
                "design_current": float,     // กระแสออกแบบ ×1.25 (A)
                "breaker": BreakerSelection, // เบรกเกอร์ที่เลือก
                "wire_size": str,            // ขนาดสาย AC (AWG/kcmil)
                "wire_ampacity": int,        // พิกัดกระแสสาย (A)
                "voltage_drop_percent": float, // แรงดันตก (%)
                "voltage_type": str,         // ประเภทแรงดัน
                "ground_wire_size": str,     // ขนาดสายดิน
            }
        """
        # ── Determine electrical parameters ──────────────────────────────
        is_three_phase = voltage in (
            VoltageType.THREE_PHASE_400V,
            VoltageType.THREE_PHASE_208V,
            VoltageType.THREE_PHASE_480V,
        )

        if voltage == VoltageType.SINGLE_PHASE_230V:
            system_voltage = 230.0
            poles = 2
            num_conductors = 3  # L + N + G
        elif voltage == VoltageType.THREE_PHASE_400V:
            system_voltage = 400.0
            poles = 3
            num_conductors = 4  # 3L + N (or 3L for delta)
        else:
            # Default to 230V single-phase
            system_voltage = 230.0
            poles = 2
            num_conductors = 3

        pf = 0.95  # Inverter PF typically 0.95–1.0 (UL 1741)

        # ── AC current ────────────────────────────────────────────────────
        # NEC 690.8(B)(1): Inverter output circuit current = inverter_rated_current × 1.25
        import math

        if is_three_phase:
            rated_current = (inverter_kw * 1000.0) / (math.sqrt(3.0) * system_voltage * pf)
        else:
            rated_current = (inverter_kw * 1000.0) / (system_voltage * pf)

        # Design current with 125% continuous factor (NEC 690.8(B)(1))
        design_current = rated_current * 1.25

        # ── Breaker selection ──────────────────────────────────────────────
        try:
            breaker: BreakerSelection = self._breaker_selector.select(
                load_current=rated_current,
                poles=poles,
                breaker_type=BreakerType.STANDARD,
                continuous_load=True,  # Inverter is a continuous source
            )
        except ValueError as exc:
            logger.error("AC breaker selection failed: %s", exc)
            breaker = BreakerSelection(
                breaker_rating=0,
                poles=poles,
                breaker_type=BreakerType.STANDARD,
                load_current=rated_current,
                ka_rating=6.0,
            )

        # ── Wire sizing ────────────────────────────────────────────────────
        try:
            wire_result: WireSizingResult = self._wire_sizer.size_with_vd(
                current=design_current,
                distance_m=distance_m,
                voltage=system_voltage,
                max_vd_percent=2.0,  # Feeder VD limit per NEC 210.19(A)(1)
                material=ConductorMaterial.COPPER,
                ambient_temp_c=35.0,  # Outdoor/attic ambient
                num_conductors=num_conductors,
                power_factor=pf,
                load_type="solar",
            )
            ground_size = self._wire_sizer.size_ground_wire(breaker.breaker_rating)
        except (ValueError, Exception) as exc:
            logger.error("AC wire sizing failed: %s", exc)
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

        result: Dict[str, Any] = {
            "rated_current": round(rated_current, 2),
            "design_current": round(design_current, 2),
            "power_factor": pf,
            "breaker_rating": breaker.breaker_rating,
            "breaker_poles": breaker.poles,
            "breaker_type": breaker.breaker_type.value,
            "wire_size": wire_result.wire_size,
            "wire_ampacity": wire_result.ampacity,
            "derated_ampacity": round(wire_result.derated_ampacity or 0.0, 2),
            "voltage_drop_v": round(wire_result.voltage_drop, 4),
            "voltage_drop_percent": round(wire_result.voltage_drop_percent, 2),
            "ground_wire_size": ground_size,
            "voltage_type": voltage.value,
            "system_voltage": system_voltage,
            "phase_count": 1 if poles <= 2 else 3,
        }

        logger.debug(
            "AC circuit: P=%.1f kW, V=%.0f V, I_rated=%.1f A, I_design=%.1f A, "
            "breaker=%d A, wire=%s, VD=%.2f%%",
            inverter_kw,
            system_voltage,
            rated_current,
            design_current,
            breaker.breaker_rating,
            wire_result.wire_size,
            wire_result.voltage_drop_percent,
        )
        return result

    @staticmethod
    def _estimate_dc_fuse_rating(design_current: float) -> int:
        """Estimate the DC fuse/breaker rating for a PV string.

        ประมาณพิกัดฟิวส์ DC สำหรับสตริง PV

        Per NEC 690.9: Overcurrent protection for PV source circuits
        shall be not less than 125% of Isc (already accounted in design_current).
        The fuse rating should be the next standard size ≥ design_current.

        Args:
            design_current: Design current after 1.25 safety factor (A)

        Returns:
            Next standard fuse rating (A)
        """
        standard_ratings = [15, 20, 25, 30, 35, 40, 45, 50, 60, 70, 80, 90, 100]
        for rating in standard_ratings:
            if rating >= design_current:
                return rating
        # Fallback: round up to nearest 10
        return int(design_current) + (10 - int(design_current) % 10)
