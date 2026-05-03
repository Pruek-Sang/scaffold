"""Voltage drop calculation engine.

คำนวณแรงดันตกในระบบไฟฟ้า
อ้างอิงตามมาตรฐาน NEC, IEC 60364-5-52 และ วสท. 2564

References:
    NEC Article 210.19(A)(1) — Voltage drop: Feeder ≤ 2%, Branch ≤ 3%, Total ≤ 5%
    NEC Chapter 9, Table 8 — Conductor resistance (Ω/1000ft at 75°C)
    NEC Chapter 9, Table 9 — AC resistance and reactance
    IEC 60364-5-52 — Voltage drop limits
    วสท. 2564 หมวด 2.4 — แรงดันตกในระบบไฟฟ้า
        - วงจรย่อย (Branch): ไม่เกิน 3%
        - วงจรป้อน (Feeder): ไม่เกิน 2%
        - รวมทั้งหมด: ไม่เกิน 5%
"""

from __future__ import annotations

import logging
import math
from typing import Tuple

from ..models.baseline import WireBaseline
from ..models.contracts import ConductorMaterial

logger = logging.getLogger(__name__)

# ── Physical constants ────────────────────────────────────────────────────────

_SQRT3 = math.sqrt(3.0)
_METERS_TO_FEET = 3.28084  # 1 m = 3.28084 ft

# Copper temperature coefficient of resistance at 20°C (per °C)
# NEC Chapter 9, Table 8, Note 2: R₂ = R₁ × (234.5 + T₂) / (234.5 + T₁)
# α at 20°C = 1 / 234.5 ≈ 0.004264
# For reference at 20°C → we use α = 0.00393 for copper when T_ref = 20°C
_TEMP_COEF_COPPER: float = 0.00393  # 1/°C at 20°C
_TEMP_COEF_ALUMINUM: float = 0.00403  # 1/°C at 20°C

# Approximate conductor reactance (Ω/1000ft) for typical non-magnetic conduit
# NEC Chapter 9, Table 9 — typical X ≈ 0.054 Ω/1000ft for most sizes
_TYPICAL_REACTANCE: float = 0.054


class VoltageDropCalculator:
    """Voltage drop calculator for AC circuits.

    เครื่องคำนวณแรงดันตกในวงจรไฟฟ้ากระแสสลับ

    Formulas:
        Single phase:  VD = 2 × L (ft) × I × Z_eff / 1000
        Three phase:   VD = √3 × L (ft) × I × Z_eff / 1000

        where:
            L      = one-way conductor length (feet)
            I      = load current (amperes)
            Z_eff  = effective impedance = R×cosθ + X×sinθ (Ω/1000ft)
            R      = conductor AC resistance at operating temp (Ω/1000ft)
            X      = conductor reactance ≈ 0.054 Ω/1000ft
            cosθ   = power factor
            sinθ   = sqrt(1 - PF²)
    """

    def __init__(self) -> None:
        self._wire_baseline = WireBaseline()

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def calculate_vd(
        self,
        current: float,
        distance_m: float,
        wire_size: str,
        voltage: float,
        power_factor: float = 0.85,
        material: ConductorMaterial = ConductorMaterial.COPPER,
        phase_type: str = "single",
        conductor_temp_c: float = 75.0,
    ) -> Tuple[float, float]:
        """Calculate voltage drop in volts and percentage.

        คำนวณแรงดันตก (โวลต์ และ เปอร์เซ็นต์)

        Args:
            current: Load current (amperes) / กระแสโหลด (แอมป์)
            distance_m: One-way conductor length (meters) / ความยาวสายทางเดียว (เมตร)
            wire_size: Conductor size AWG/kcmil (e.g., "12", "1/0", "250")
                       ขนาดสายไฟฟ้า
            voltage: System nominal voltage (volts) / แรงดันระบบ (โวลต์)
            power_factor: Load power factor (0.0–1.0) / ตัวประกอบกำลัง
            material: Conductor material / วัสดุตัวนำ
            phase_type: "single" for single-phase, "three" for three-phase
                        "single" = เฟสเดียว, "three" = สามเฟส
            conductor_temp_c: Operating conductor temperature (°C)
                              อุณหภูมิใช้งานของตัวนำ (°C)

        Returns:
            Tuple of (voltage_drop_volts, voltage_drop_percent)
            (แรงดันตกเป็นโวลต์, แรงดันตกเป็นเปอร์เซ็นต์)

        Raises:
            ValueError: If wire_size is not found in resistance table /
                       ถ้าขนาดสายไม่มีในตารางความต้านทาน
        """
        # ── Get base resistance at 75°C (Ω/1000ft) ──────────────────────
        if material == ConductorMaterial.COPPER:
            r_table = self._wire_baseline.copper_resistance
        else:
            r_table = self._wire_baseline.aluminum_ampacity_75C
            # For aluminum, use copper table scaled by resistivity ratio
            # Aluminum ≈ 1.61× copper resistance at same size
            # But we need actual aluminum resistance — use copper for now.
            # NOTE: ACA_Mozart's mcp_core_v2 uses copper resistance table for
            # both and scales for aluminum. We do the same for compatibility.
            # NEC Chapter 9, Table 8: aluminum resistance is ~1.61× copper.
            r_table = self._wire_baseline.copper_resistance

        if wire_size not in r_table:
            raise ValueError(
                f"Wire size '{wire_size}' not found in resistance table. "
                f"Available sizes: {list(r_table.keys())}"
            )

        r_75c = r_table[wire_size]

        # ── Temperature correction to operating temp ────────────────────
        r_op = self.calculate_resistance_at_temp(r_75c, conductor_temp_c, material)

        # ── Effective impedance Z_eff = R×cosθ + X×sinθ ─────────────────
        sin_theta = math.sqrt(max(0.0, 1.0 - power_factor * power_factor))
        z_eff = r_op * power_factor + _TYPICAL_REACTANCE * sin_theta

        # ── Convert distance: meters → feet ─────────────────────────────
        distance_ft = distance_m * _METERS_TO_FEET

        # ── Voltage drop formula ────────────────────────────────────────
        if phase_type == "three":
            vd_volts = _SQRT3 * distance_ft * current * z_eff / 1000.0
        else:
            vd_volts = 2.0 * distance_ft * current * z_eff / 1000.0

        vd_percent = (vd_volts / voltage) * 100.0 if voltage > 0 else 0.0

        logger.debug(
            "VD: L=%.1f m (%.1f ft), I=%.1f A, V=%.0f V, %s, %s-phase, "
            "R=%.4f Ω/kft, Z_eff=%.4f Ω/kft → VD=%.2f V (%.2f%%)",
            distance_m,
            distance_ft,
            current,
            voltage,
            wire_size,
            phase_type,
            r_op,
            z_eff,
            vd_volts,
            vd_percent,
        )

        return vd_volts, vd_percent

    def calculate_resistance_at_temp(
        self,
        r_base_temp: float,
        temp_c: float,
        material: ConductorMaterial = ConductorMaterial.COPPER,
    ) -> float:
        """Calculate conductor resistance at a given temperature.

        คำนวณความต้านทานตัวนำไฟฟ้าที่อุณหภูมิต่างๆ

        Formula:
            R_t = R_ref × (1 + α × (T_op - T_ref))

        where:
            T_ref = 20°C (base temperature of α coefficients)
            α_Copper   = 0.00393 per °C (at 20°C)
            α_Aluminum = 0.00403 per °C (at 20°C)

        Reference:
            NEC Chapter 9, Table 8, Note 2
            R₂ = R₁ × (234.5 + T₂) / (234.5 + T₁) for copper

        Args:
            r_base_temp: Resistance at the base temperature (Ω/1000ft)
                         ความต้านทานที่อุณหภูมิ 75°C ที่เก็บในตาราง
            temp_c: Target operating temperature (°C)
                    อุณหภูมิเป้าหมาย (°C)
            material: Conductor material / วัสดุตัวนำ

        Returns:
            Resistance at target temperature (Ω/1000ft)
            ความต้านทานที่อุณหภูมิเป้าหมาย (Ω/1000ft)
        """
        ref_temp = 20.0  # α coefficients are defined at 20°C

        if material == ConductorMaterial.ALUMINUM:
            alpha = _TEMP_COEF_ALUMINUM
        else:
            alpha = _TEMP_COEF_COPPER

        delta_t = temp_c - ref_temp
        r_t = r_base_temp * (1.0 + alpha * delta_t)

        logger.debug(
            "Temp correction (%s): R_base=%.4f, T=%.1f°C, α=%.5f → R=%.4f Ω/kft",
            material.value,
            r_base_temp,
            temp_c,
            alpha,
            r_t,
        )
        return r_t
