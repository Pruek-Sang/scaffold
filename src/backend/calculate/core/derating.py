"""Derating factor calculator for conductor ampacity correction.

เครื่องคำนวณปัจจัยลดทอนพิกัดกระแสของสายไฟฟ้า
อ้างอิงตามมาตรฐาน IEC 60364-5-52, NEC 310.15(B)(2)(a), และ วสท. 2564

References:
    DF001: Conductor grouping — IEC 60364-5-52 / EIT Guidelines
    DF002: Ambient temperature correction — NEC Table 310.15(B)(2)(a)
    DF003: Soil thermal resistivity — IEC 60287
    DF004: Thermal insulation — IEC 60364-5-52
    วสท. 2564 ภาคผนวก — ตารางตัวคูณลดทอน

Factors are multiplicative:
    total_factor = temp_factor × grouping_factor × soil_factor × insulation_factor
"""

from __future__ import annotations

import logging
from typing import Tuple

from ..models.baseline import DeratingFactors

logger = logging.getLogger(__name__)


class DeratingCalculator:
    """Derating factor calculator for conductor ampacity.

    เครื่องคำนวณปัจจัยลดทอนรวมของสายไฟฟ้า
    ใช้ DeratingFactors จาก baseline.py เพื่อคำนวณปัจจัยต่างๆ

    The total derating factor is applied as:
        effective_ampacity = base_ampacity × total_factor

    For load adjustment:
        required_ampacity = load_current / total_factor
    """

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def calculate(
        self,
        ambient_temp_c: float = 30.0,
        num_conductors: int = 3,
        conductor_temp_rating: int = 75,
        soil_resistivity: float = 0.0,
        insulation_thickness_mm: float = 0.0,
    ) -> Tuple[float, dict]:
        """Calculate total derating factor and per-factor breakdown.

        คำนวณปัจจัยลดทอนรวมและรายละเอียดแต่ละปัจจัย

        Derating factors computed:
            - temperature: Ambient temperature correction (NEC 310.15(B)(2)(a))
            - grouping: Conductor grouping (IEC 60364-5-52 / EIT)
            - soil: Soil thermal resistivity (IEC 60287, only if > 0)
            - insulation: Thermal insulation (IEC 60364-5-52)

        Args:
            ambient_temp_c: Ambient temperature in Celsius (°C)
                            อุณหภูมิแวดล้อม (°C) — default 30°C (standard)
            num_conductors: Number of current-carrying conductors
                            จำนวนตัวนำที่นำกระแส — default 3 (typical circuit)
            conductor_temp_rating: Conductor insulation temperature rating
                                   60, 75, or 90°C
                                   พิกัดอุณหภูมิฉนวน (°C) — default 75°C
            soil_resistivity: Soil thermal resistivity (K·m/W).
                              Use 0.0 if not buried in soil.
                              ค่าความต้านทานความร้อนของดิน (K·m/W)
                              0.0 = ไม่ได้ฝังดิน
            insulation_thickness_mm: Thermal insulation thickness (mm).
                                     Use 0.0 if no thermal insulation.
                                     ความหนาฉนวนกันความร้อน (มม.)
                                     0.0 = ไม่มีฉนวนกันความร้อน

        Returns:
            Tuple of (total_factor, breakdown_dict) where breakdown_dict has:
                - "temperature": float — ปัจจัยอุณหภูมิ
                - "grouping": float — ปัจจัยการจัดกลุ่ม
                - "soil": float — ปัจจัยสภาพดิน
                - "insulation": float — ปัจจัยฉนวนกันความร้อน
                - "total": float — ปัจจัยรวม (ผลคูณของทั้งหมด)

        Raises:
            ValueError: If any parameter is negative / ถ้าพารามิเตอร์ติดลบ
        """
        # ── Input validation ────────────────────────────────────────────
        if ambient_temp_c < -20:
            raise ValueError(
                f"Ambient temperature {ambient_temp_c}°C is unreasonably low"
            )
        if num_conductors < 1:
            raise ValueError(
                f"Number of conductors must be >= 1, got {num_conductors}"
            )
        if conductor_temp_rating not in (60, 75, 90):
            raise ValueError(
                f"Conductor temp rating must be 60, 75, or 90°C, "
                f"got {conductor_temp_rating}"
            )
        if soil_resistivity < 0:
            raise ValueError(
                f"Soil resistivity must be >= 0, got {soil_resistivity}"
            )
        if insulation_thickness_mm < 0:
            raise ValueError(
                f"Insulation thickness must be >= 0, got {insulation_thickness_mm}"
            )

        # ── Compute factors ─────────────────────────────────────────────
        temp_factor = DeratingFactors.get_temperature_factor(
            ambient_temp_c, conductor_temp_rating
        )
        grouping_factor = DeratingFactors.get_grouping_factor(num_conductors)
        soil_factor = (
            DeratingFactors.get_soil_factor(soil_resistivity)
            if soil_resistivity > 0
            else 1.0
        )
        insulation_factor = DeratingFactors.get_insulation_factor(
            insulation_thickness_mm
        )

        total = temp_factor * grouping_factor * soil_factor * insulation_factor

        # Clamp to reasonable range
        total = max(0.1, min(1.0, total))

        breakdown = {
            "temperature": round(temp_factor, 4),
            "grouping": round(grouping_factor, 4),
            "soil": round(soil_factor, 4),
            "insulation": round(insulation_factor, 4),
            "total": round(total, 4),
        }

        logger.debug(
            "Derating: T=%.1f°C, n=%d cond, T_rate=%d°C, soil=%.1f, "
            "insul=%.0fmm → temp=%.3f, group=%.3f, soil=%.3f, insul=%.3f, "
            "total=%.4f",
            ambient_temp_c,
            num_conductors,
            conductor_temp_rating,
            soil_resistivity,
            insulation_thickness_mm,
            temp_factor,
            grouping_factor,
            soil_factor,
            insulation_factor,
            total,
        )

        return total, breakdown

    def adjust_load_for_derating(
        self,
        load_power_watts: float,
        total_derating: float,
    ) -> float:
        """Adjust load power upward to account for derating.

        ปรับปรุงกำลังโหลดเพื่อชดเชยการลดทอนพิกัด

        When a conductor is derated, its effective ampacity is reduced.
        To carry the same load, a larger conductor (or lower derating) is needed.

        The equivalent power that must be sized for:
            effective_power = load_power / total_derating

        Formula:
            P_effective = P_load / DF_total

        where DF_total is the total derating factor (0.0 < DF_total ≤ 1.0).

        Args:
            load_power_watts: Actual load power (watts)
                              กำลังโหลดจริง (วัตต์)
            total_derating: Total derating factor (0.0 to 1.0)
                            ปัจจัยลดทอนรวม (0.0 ถึง 1.0)

        Returns:
            Adjusted power for sizing (watts)
            กำลังไฟฟ้าที่ปรับแล้วสำหรับการเลือกขนาดสาย (วัตต์)

        Raises:
            ValueError: If total_derating is <= 0 or > 1
                       ถ้าปัจจัยลดทอน <= 0 หรือ > 1
        """
        if total_derating <= 0.0:
            raise ValueError(
                f"Total derating factor must be positive, got {total_derating}"
            )
        if total_derating > 1.0:
            raise ValueError(
                f"Total derating factor cannot exceed 1.0, got {total_derating}. "
                "Derating factors should be <= 1.0."
            )

        adjusted_power = load_power_watts / total_derating

        logger.debug(
            "Load adjustment: P=%.0f W, DF=%.4f → P_eff=%.0f W",
            load_power_watts,
            total_derating,
            adjusted_power,
        )

        return adjusted_power
