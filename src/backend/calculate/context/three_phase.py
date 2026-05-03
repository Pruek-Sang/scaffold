"""Advanced 3-phase electrical calculations — Phase 1 (Basic) injector.

โมดูลคำนวณระบบสามเฟสแบบสมบูรณ์ — Phase 1 (พื้นฐาน):
  - แรงดันตก 3 เฟส: VD = √3 × I × L × Z_eff / V (line-to-line)
  - กำลังไฟฟ้า 3 เฟส: S = √3 × V_L × I_L (kVA), P = S × cosθ (kW)
  - กระแส Neutron สำหรับโหลดไม่สมดุล
  - แนะนำอัปเกรดเป็น 3 เฟสเมื่อโหลด > 15 kW

References:
    NEC Article 215.2(A)(1) — Feeder voltage drop (2% limit)
    NEC Article 210.19(A)(1) — Branch circuit voltage drop (3% limit)
    NEC Article 220.82 — Load calculations
    IEC 60038 — Standard voltages (230/400 V)
    วสท. 2564 หมวด 2.4 — แรงดันตกในระบบไฟฟ้า
    วสท. 2564 หมวด 3 — การคำนวณโหลดสามเฟส
"""

from __future__ import annotations

import logging
import math
from typing import Any, Dict, Optional

from ..core.voltage_drop import VoltageDropCalculator
from ..models.contracts import (
    ConductorMaterial,
    DesignRequest,
    DesignResult,
    VoltageType,
)

logger = logging.getLogger(__name__)

# ── Physical constants ─────────────────────────────────────────────────────────

SQRT3 = math.sqrt(3.0)
"""√3 ≈ 1.732 — constant for 3-phase calculations."""

VOLTAGE_3PH_380V = 380.0
"""Typical Thai 3-phase line-to-line voltage (380 V L-L ≈ 230 V L-N)."""

SINGLE_PHASE_MAX_KW = 15.0
"""Threshold above which a 3-phase upgrade is suggested (kW)."""


# ──────────────────────────────────────────────────────────────────────────────
#  ThreePhaseInjector
# ──────────────────────────────────────────────────────────────────────────────


class ThreePhaseInjector:
    """Advanced 3-phase engineering calculations — Phase 1 (Basic).

    เครื่องคำนวณและเพิ่มข้อมูลระบบสามเฟสในผลลัพธ์การออกแบบ

    This injector:
      1. Detects whether the design uses a 3-phase service voltage.
      2. Calculates 3-phase voltage drop for all circuits.
      3. Computes neutral current for unbalanced loads.
      4. Suggests a 3-phase upgrade if single-phase load exceeds 15 kW.
      5. Stores results in ``result.metadata['three_phase']``.
    """

    def __init__(self) -> None:
        self._vd_calc = VoltageDropCalculator()

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def should_inject(self, request: DesignRequest) -> bool:
        """Determine whether 3-phase injection is applicable.

        ตรวจสอบว่าระบบเป็นสามเฟสหรือไม่

        Returns ``True`` when the service voltage is a three-phase type.

        Args:
            request: The design request to inspect.

        Returns:
            True if the system is 3-phase.
        """
        if request.service_voltage in (
            VoltageType.THREE_PHASE_400V,
            VoltageType.THREE_PHASE_208V,
            VoltageType.THREE_PHASE_480V,
        ):
            logger.debug(
                "Three-phase injection triggered: voltage=%s",
                request.service_voltage.value,
            )
            return True

        logger.debug(
            "Three-phase injection skipped: voltage=%s (not 3-phase)",
            request.service_voltage.value,
        )
        return False

    def inject(self, request: DesignRequest, result: DesignResult) -> DesignResult:
        """Perform 3-phase calculations and attach results to the DesignResult.

        คำนวณข้อมูลสามเฟสและแนบผลลัพธ์เข้ากับ DesignResult

        Steps:
          1. Calculate 3-phase VD for all wire_sizing entries.
          2. Compute power metrics (kVA, kW, kVAR) per circuit group.
          3. Calculate neutral current imbalance for 3-phase loads.
          4. Suggest 3-phase upgrade if single-phase load > 15 kW.
          5. Store everything in ``result.metadata['three_phase']``.

        Args:
            request: The original design request (used for voltage info).
            result: The DesignResult to modify in place.

        Returns:
            The same DesignResult instance (modified in place).
        """
        # ── Determine line-to-line voltage ──────────────────────────────
        line_voltage = self._resolve_line_voltage(request.service_voltage)
        neutral_currents: Dict[str, Dict[str, float]] = {}

        # ── Step 1: 3-phase VD for every wire sizing entry ──────────────
        three_phase_vd: Dict[str, Dict[str, Any]] = {}
        for key, wire_result in result.wire_sizing.items():
            # Estimate current from the wire's ampacity at the VD percentage
            # We use the load current stored in the breaker selection if available
            load_current = self._estimate_load_current(
                key, result, wire_result.voltage_drop,
            )
            # Estimate distance from VD formula (reverse-engineer)
            distance_m = self._estimate_distance_from_vd(
                vd_volts=wire_result.voltage_drop,
                current=load_current,
                wire_size=wire_result.wire_size,
                voltage=line_voltage,
                material=wire_result.material,
            )

            vd_volts, vd_percent = self.calculate_3phase_vd(
                current_a=load_current,
                distance_m=distance_m,
                wire_size=wire_result.wire_size,
                voltage_v=line_voltage,
                power_factor=0.85,
                material=wire_result.material,
            )

            three_phase_vd[key] = {
                "load_current_a": round(load_current, 2),
                "distance_m": round(distance_m, 1),
                "vd_volts": round(vd_volts, 4),
                "vd_percent": round(vd_percent, 2),
                "wire_size": wire_result.wire_size,
                "compliant_3ph_vd": vd_percent <= 3.0,
            }

        # ── Step 2: 3-phase power for every circuit group ───────────────
        three_phase_power: Dict[str, Dict[str, float]] = {}
        for group in result.grouped_circuits:
            if self._is_three_phase_voltage(group.voltage):
                power = self.calculate_3phase_power(
                    line_voltage_v=line_voltage,
                    line_current_a=group.total_current,
                    power_factor=0.85,
                )
                three_phase_power[group.circuit_id] = power

        # ── Step 3: Neutral current from unbalanced loads ───────────────
        # Attempt to group circuits into 3-phase bundles (A, B, C phases)
        phase_groups = self._group_circuits_by_phase(result.grouped_circuits)
        for group_key, (i_a, i_b, i_c) in phase_groups.items():
            neutral = self.calculate_neutral_current(i_a, i_b, i_c)
            neutral_currents[group_key] = neutral

        # ── Step 4: Suggest 3-phase upgrade ─────────────────────────────
        total_single_phase_kw = self._compute_total_single_phase_kw(
            result.grouped_circuits,
        )
        upgrade_warning = self.suggest_upgrade_to_3phase(total_single_phase_kw)

        # ── Assemble metadata ───────────────────────────────────────────
        meta: Dict[str, Any] = {
            "line_voltage_v": line_voltage,
            "phase_voltage_v": round(line_voltage / SQRT3, 1),
            "circuit_vd": three_phase_vd,
            "circuit_power": three_phase_power,
            "neutral_currents": neutral_currents,
            "total_single_phase_kw": round(total_single_phase_kw, 2),
        }

        if upgrade_warning is not None:
            meta["upgrade_suggestion"] = upgrade_warning
            if upgrade_warning not in result.warnings:
                result.warnings.append(upgrade_warning)

        # Store in result.metadata
        if result.metadata is None:
            result.metadata = {}
        result.metadata["three_phase"] = meta

        logger.info(
            "Three-phase injection complete: %d circuits, %d groups, "
            "single-phase total=%.2f kW",
            len(three_phase_vd),
            len(three_phase_power),
            total_single_phase_kw,
        )

        return result

    # ──────────────────────────────────────────────────────────────────────────
    #  Calculation Methods
    # ──────────────────────────────────────────────────────────────────────────

    def calculate_3phase_vd(
        self,
        current_a: float,
        distance_m: float,
        wire_size: str,
        voltage_v: float = VOLTAGE_3PH_380V,
        power_factor: float = 0.85,
        material: ConductorMaterial = ConductorMaterial.COPPER,
    ) -> tuple[float, float]:
        """Calculate 3-phase voltage drop.

        คำนวณแรงดันตกในระบบสามเฟส

        Formula:
            VD (V) = √3 × I × L (ft) × Z_eff / 1000
            VD (%) = VD(V) / V_L-L × 100

        where:
            Z_eff = R × cosθ + X × sinθ (Ω/1000ft at operating temperature)

        References:
            NEC Chapter 9, Table 9 — AC resistance and reactance
            วสท. 2564 หมวด 2.4 — แรงดันตก: วงจรป้อน ≤ 2%, วงจรย่อย ≤ 3%

        Args:
            current_a: Load current in amperes / กระแสโหลด (แอมป์)
            distance_m: One-way conductor length in meters /
                        ความยาวสายทางเดียว (เมตร)
            wire_size: Conductor size AWG/kcmil (e.g., "12", "1/0", "250")
                       ขนาดสายไฟฟ้า
            voltage_v: Line-to-line voltage (volts) / แรงดัน line-to-line
                       Default 380 V (Thai standard)
            power_factor: Load power factor / ตัวประกอบกำลัง (default 0.85)
            material: Conductor material / วัสดุตัวนำ (default copper)

        Returns:
            Tuple of (voltage_drop_volts, voltage_drop_percent)
            (แรงดันตกเป็นโวลต์, แรงดันตกเป็นเปอร์เซ็นต์)

        Raises:
            ValueError: If wire_size is not in the resistance table.
        """
        return self._vd_calc.calculate_vd(
            current=current_a,
            distance_m=distance_m,
            wire_size=wire_size,
            voltage=voltage_v,
            power_factor=power_factor,
            material=material,
            phase_type="three",
            conductor_temp_c=75.0,
        )

    def calculate_3phase_power(
        self,
        line_voltage_v: float,
        line_current_a: float,
        power_factor: float,
    ) -> Dict[str, float]:
        """Calculate 3-phase power metrics.

        คำนวณกำลังไฟฟ้าในระบบสามเฟส

        Formulas (balanced load):
            S_apparent = √3 × V_L × I_L          (VA)
            P_active   = S × cosθ                 (W)
            Q_reactive = S × sinθ                 (VAR)

        References:
            IEC 60038 — Standard voltages
            วสท. 2564 หมวด 3.3 — การคำนวณกำลังไฟฟ้าสามเฟส

        Args:
            line_voltage_v: Line-to-line voltage (volts)
                            แรงดัน line-to-line (โวลต์)
            line_current_a: Line current (amperes)
                            กระแส line (แอมป์)
            power_factor: Power factor (cosθ) / ตัวประกอบกำลัง

        Returns:
            Dictionary with keys:
                - "apparent_kva" (float): S = √3 × V × I / 1000
                - "active_kw" (float): P = S × cosθ
                - "reactive_kvar" (float): Q = S × sinθ
                - "power_factor" (float): cosθ
        """
        sin_theta = math.sqrt(max(0.0, 1.0 - power_factor * power_factor))

        s_va = SQRT3 * line_voltage_v * line_current_a
        s_kva = s_va / 1000.0
        p_kw = s_kva * power_factor
        q_kvar = s_kva * sin_theta

        return {
            "apparent_kva": round(s_kva, 4),
            "active_kw": round(p_kw, 4),
            "reactive_kvar": round(q_kvar, 4),
            "power_factor": power_factor,
        }

    def calculate_neutral_current(
        self,
        i_a: float,
        i_b: float,
        i_c: float,
    ) -> Dict[str, float]:
        """Calculate neutral current for unbalanced 3-phase load.

        คำนวณกระแส Neutron สำหรับโหลดสามเฟสที่ไม่สมดุล

        Formula:
            I_n = √(I_a² + I_b² + I_c² - I_a×I_b - I_b×I_c - I_c×I_a)

        For a perfectly balanced load (Ia = Ib = Ic): In = 0.
        For a single-phase load on a 3-phase system: worst-case In = max(Ia, Ib, Ic).

        References:
            IEEE Std 141 — Electric Power Distribution for Industrial Plants
            วสท. 2564 หมวด 3 — โหลดไม่สมดุลในระบบสามเฟส

        Args:
            i_a: Phase A current (amperes) / กระแสเฟส A
            i_b: Phase B current (amperes) / กระแสเฟส B
            i_c: Phase C current (amperes) / กระแสเฟส C

        Returns:
            Dictionary with:
                - "neutral_current_a" (float): Calculated neutral current
                - "phase_a" (float): Phase A current
                - "phase_b" (float): Phase B current
                - "phase_c" (float): Phase C current
                - "average_current" (float): (Ia + Ib + Ic) / 3
                - "max_imbalance_percent" (float): Max deviation from average as %
                - "recommend_upsize" (bool): True if imbalance > 20%
                - "recommendation" (str): Suggestion text
        """
        average = (i_a + i_b + i_c) / 3.0

        # Neutral current formula for wye-connected unbalanced load
        neutral_current = math.sqrt(
            max(
                0.0,
                i_a * i_a
                + i_b * i_b
                + i_c * i_c
                - i_a * i_b
                - i_b * i_c
                - i_c * i_a,
            )
        )

        # Calculate imbalance percentage per phase
        max_deviation = 0.0
        if average > 0.0:
            deviations = [
                abs(i - average) / average * 100.0 for i in (i_a, i_b, i_c)
            ]
            max_deviation = max(deviations)
        else:
            max_deviation = 0.0

        recommend_upsize = max_deviation > 20.0
        if recommend_upsize:
            recommendation = (
                f"Phase imbalance is {max_deviation:.1f}% (> 20% threshold). "
                f"Recommend upsizing neutral conductor. "
                f"Neutral current = {neutral_current:.2f} A "
                f"(avg phase = {average:.2f} A)."
            )
        else:
            recommendation = (
                f"Phase imbalance is {max_deviation:.1f}% (≤ 20%, acceptable). "
                f"Neutral current = {neutral_current:.2f} A."
            )

        logger.debug(
            "Neutral current: Ia=%.2f, Ib=%.2f, Ic=%.2f → In=%.2f A "
            "(imbalance=%.1f%%)",
            i_a,
            i_b,
            i_c,
            neutral_current,
            max_deviation,
        )

        return {
            "neutral_current_a": round(neutral_current, 4),
            "phase_a": i_a,
            "phase_b": i_b,
            "phase_c": i_c,
            "average_current": round(average, 4),
            "max_imbalance_percent": round(max_deviation, 2),
            "recommend_upsize": recommend_upsize,
            "recommendation": recommendation,
        }

    def suggest_upgrade_to_3phase(self, total_load_kw: float) -> Optional[str]:
        """Check if single-phase load warrants a 3-phase upgrade suggestion.

        ตรวจสอบว่าโหลดเฟสเดียวควรอัปเกรดเป็นสามเฟสหรือไม่

        วสท. 2564 แนะนำให้ใช้ระบบสามเฟสเมื่อโหลดรวมเกิน 15 kW
        เพื่อลดแรงดันตกและลดขนาดสายไฟฟ้า

        Args:
            total_load_kw: Total single-phase load in kW /
                           โหลดเฟสเดียวรวม (กิโลวัตต์)

        Returns:
            Warning message string if upgrade is recommended, else None.
            ข้อความเตือนถ้าแนะนำให้อัปเกรด, หรือ None ถ้าไม่จำเป็น
        """
        if total_load_kw > SINGLE_PHASE_MAX_KW:
            msg = (
                f"Total single-phase load is {total_load_kw:.2f} kW "
                f"(exceeds {SINGLE_PHASE_MAX_KW:.0f} kW threshold). "
                f"Recommend upgrading to 3-phase system (400V 3-phase) "
                f"to reduce voltage drop and conductor sizes. "
                f"วสท. 2564 แนะนำให้ใช้ระบบสามเฟสเมื่อโหลดรวมเกิน "
                f"{SINGLE_PHASE_MAX_KW:.0f} kW"
            )
            logger.info("3-phase upgrade suggested: %.2f kW > %.0f kW", total_load_kw, SINGLE_PHASE_MAX_KW)
            return msg

        logger.debug("No 3-phase upgrade needed: %.2f kW ≤ %.0f kW", total_load_kw, SINGLE_PHASE_MAX_KW)
        return None

    # ──────────────────────────────────────────────────────────────────────────
    #  Internal helpers
    # ──────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _resolve_line_voltage(voltage_type: VoltageType) -> float:
        """Map a VoltageType enum to a numeric line-to-line voltage.

        แปลง VoltageType เป็นค่าแรงดัน line-to-line (โวลต์)

        Args:
            voltage_type: The service voltage type.

        Returns:
            Line-to-line voltage in volts. Defaults to 380 V if unknown.
        """
        voltage_map: Dict[VoltageType, float] = {
            VoltageType.THREE_PHASE_400V: 380.0,
            VoltageType.THREE_PHASE_208V: 208.0,
            VoltageType.THREE_PHASE_480V: 480.0,
            VoltageType.SINGLE_PHASE_230V: 230.0,
            VoltageType.SINGLE_PHASE_120V: 120.0,
            VoltageType.SINGLE_PHASE_240V: 240.0,
        }
        return voltage_map.get(voltage_type, VOLTAGE_3PH_380V)

    @staticmethod
    def _is_three_phase_voltage(voltage: VoltageType) -> bool:
        """Check if a VoltageType is a 3-phase type.

        ตรวจสอบว่าเป็นระบบสามเฟสหรือไม่

        Args:
            voltage: The voltage type to check.

        Returns:
            True if it's a three-phase type.
        """
        return voltage in (
            VoltageType.THREE_PHASE_400V,
            VoltageType.THREE_PHASE_208V,
            VoltageType.THREE_PHASE_480V,
        )

    def _estimate_load_current(
        self,
        key: str,
        result: DesignResult,
        vd_volts: float,
    ) -> float:
        """Estimate load current for a circuit from breaker or wire data.

        คาดการณ์กระแสโหลดจากข้อมูลเบรกเกอร์หรือสายไฟฟ้า

        Args:
            key: The wire sizing / breaker key (load_id or circuit_id).
            result: The DesignResult containing breaker selections.
            vd_volts: Voltage drop in volts (used as fallback).

        Returns:
            Estimated load current in amperes.
        """
        # Try to get from breaker selection
        breaker = result.breaker_selections.get(key)
        if breaker is not None and breaker.load_current > 0:
            return breaker.load_current

        # Fallback: use a proxy from wire ampacity
        wire_result = result.wire_sizing.get(key)
        if wire_result is not None:
            # Rough estimate: assume VD percent was ~2% for feeder, 3% for branch
            # Use the wire ampacity as a conservative upper bound
            return float(wire_result.ampacity) * 0.8  # 80% loading typical

        return 10.0  # Conservative default

    def _estimate_distance_from_vd(
        self,
        vd_volts: float,
        current: float,
        wire_size: str,
        voltage: float,
        material: ConductorMaterial = ConductorMaterial.COPPER,
    ) -> float:
        """Reverse-estimate conductor distance from known voltage drop.

        คำนวณระยะทางย้อนกลับจากค่าแรงดันตกที่ทราบ

        This is an approximation — uses single-phase formula and typical Z.

        Args:
            vd_volts: Known voltage drop in volts.
            current: Load current in amperes.
            wire_size: Wire size string.
            voltage: System voltage.
            material: Conductor material.

        Returns:
            Estimated one-way distance in meters.
        """
        if current <= 0 or vd_volts <= 0:
            return 10.0  # Return minimum default

        # We need Z_eff — get R from baseline
        from ..models.baseline import WireBaseline

        baseline = WireBaseline()
        r_75c = baseline.copper_resistance.get(wire_size, 1.0)

        # Temperature correction at 75°C — use nominal
        coef = 0.00393 if material == ConductorMaterial.COPPER else 0.00403
        r_op = r_75c * (1.0 + coef * (75.0 - 20.0))

        # Approximate Z_eff with PF = 0.85
        sin_theta = math.sqrt(max(0.0, 1.0 - 0.85 * 0.85))
        # Use typical reactance from voltage_drop module
        z_eff = r_op * 0.85 + 0.054 * sin_theta

        # VD formula: VD = 2 × L_ft × I × Z_eff / 1000 (single-phase)
        # or VD = √3 × L_ft × I × Z_eff / 1000 (three-phase)
        # We don't know phase, use average: factor ~ 1.866
        factor = 2.0  # Conservative (single-phase = longer distance)
        distance_ft = (vd_volts * 1000.0) / (factor * current * z_eff + 1e-9)
        distance_m = distance_ft / 3.28084

        return max(distance_m, 1.0)  # At least 1 meter

    @staticmethod
    def _group_circuits_by_phase(
        circuit_groups: list,
    ) -> Dict[str, tuple[float, float, float]]:
        """Group circuits into hypothetical 3-phase bundles.

        จัดกลุ่มวงจรเป็นชุดสามเฟสสมมติ

        In a real application, this would use actual phase assignments.
        For Phase 1, we assume circuits are evenly distributed.

        Args:
            circuit_groups: List of CircuitGroup objects.

        Returns:
            Dict mapping group keys to (Ia, Ib, Ic) tuples.
        """
        result: Dict[str, tuple[float, float, float]] = {}
        phases = [0.0, 0.0, 0.0]

        for i, group in enumerate(circuit_groups):
            phase_idx = i % 3
            phases[phase_idx] += group.total_current

        # Create a total bundle
        result["total_unbalanced"] = (phases[0], phases[1], phases[2])

        return result

    @staticmethod
    def _compute_total_single_phase_kw(circuit_groups: list) -> float:
        """Compute total single-phase load in kW.

        คำนวณโหลดเฟสเดียวรวมเป็นกิโลวัตต์

        Args:
            circuit_groups: List of CircuitGroup objects.

        Returns:
            Total single-phase power in kW.
        """
        total_w = 0.0
        for group in circuit_groups:
            total_w += group.total_power

        return total_w / 1000.0
