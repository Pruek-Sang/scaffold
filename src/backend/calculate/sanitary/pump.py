"""Water Pump Selection — การเลือกขนาดปั๊มน้ำ.

อ้างอิง
-------
ASPE Plumbing Design Handbook
Hazen-Williams Formula — Friction head loss
Thai common pump types (บ้านเดี่ยว / อาคารสูง)
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple


# Thai commercial pump recommendations:
# (Q_Ls_range, H_m_range, pump_type, HP)
_PUMP_RECOMMENDATIONS: List[Tuple[float, float, float, float, str, str]] = [
    (0.0, 0.5, 5.0, 50.0, "Constant Pressure Pump (ปั๊มน้ำอัตโนมัติ)", "0.16 HP (150-400 W)"),
    (0.5, 1.5, 10.0, 30.0, "Submersible Pump (ปั๊มบาดาล)", "0.5 HP"),
    (1.5, 3.0, 15.0, 40.0, "Booster Pump (ปั๊มเพิ่มแรงดัน)", "1.0 HP"),
    (3.0, 5.0, 20.0, 60.0, "Booster Pump (ปั๊มเพิ่มแรงดัน)", "2.0 HP"),
    (5.0, 10.0, 30.0, 80.0, "Multi-stage Pump (ปั๊มแบบหลายสเตจ)", "3.0-5.0 HP"),
]

# Water properties
RHO: float = 1000.0  # kg/m³
G: float = 9.81  # m/s²


class PumpSizing:
    """Water Pump Selection — การเลือกขนาดปั๊มน้ำ.

    Covers total dynamic head calculation (static + friction + residual),
    pump power estimation, and commercial pump recommendation for the
    Thai market.
    """

    @staticmethod
    def total_head(
        static_head_m: float,
        pipe_length_m: float,
        Q_Ls: float,
        d_mm: float,
        C: float = 150,
        residual_pressure_m: float = 7.0,
    ) -> dict:
        """คำนวณเฮดรวมของปั๊ม (Total Dynamic Head).

        ``H_total = H_static + H_friction + H_residual``

        โดย H_friction คำนวณจาก Hazen-Williams:
        ``hf = 10.67 × L × Q¹·⁸⁵² / (C¹·⁸⁵² × d⁴·⁸⁷)``

        Parameters
        ----------
        static_head_m : float
            ความสูงส่งน้ำ (m) — elevation difference
        pipe_length_m : float
            ความยาวท่อรวม (m) — รวมความยาวท่อดูด + ส่ง
        Q_Ls : float
            อัตราการไหล (L/s)
        d_mm : float
            เส้นผ่านศูนย์กลางท่อ (mm)
        C : float, optional
            Hazen-Williams coefficient, default 150 (PVC)
        residual_pressure_m : float, optional
            ความดันตกค้างที่จุดใช้น้ำสูงสุด (m), default 7.0 (≈ 10 psi)

        Returns
        -------
        dict
            ``{static_head_m, friction_head_m, residual_pressure_m,
               total_head_m, Q_Ls, d_mm, C}``
        """
        if static_head_m < 0:
            raise ValueError("static_head_m ต้องไม่ติดลบ")
        if pipe_length_m <= 0:
            raise ValueError("pipe_length_m ต้องมากกว่า 0")
        if Q_Ls <= 0:
            raise ValueError("Q_Ls ต้องมากกว่า 0")
        if d_mm <= 0:
            raise ValueError("d_mm ต้องมากกว่า 0")
        if residual_pressure_m < 0:
            raise ValueError("residual_pressure_m ต้องไม่ติดลบ")

        Q_m3s = Q_Ls / 1000.0
        d_m = d_mm / 1000.0

        friction_head_m = 10.67 * pipe_length_m * Q_m3s ** 1.852 / (C ** 1.852 * d_m ** 4.87)
        total_head_m = static_head_m + friction_head_m + residual_pressure_m

        return {
            "static_head_m": static_head_m,
            "friction_head_m": round(friction_head_m, 3),
            "residual_pressure_m": residual_pressure_m,
            "total_head_m": round(total_head_m, 3),
            "Q_Ls": Q_Ls,
            "d_mm": d_mm,
            "C": C,
        }

    @staticmethod
    def pump_power(
        Q_m3s: float,
        H_m: float,
        efficiency: float = 0.65,
    ) -> dict:
        """คำนวณกำลังของปั๊ม (Pump Power).

        ``P = (ρ × g × Q × H) / η`` (Watts)

        Parameters
        ----------
        Q_m3s : float
            อัตราการไหล (m³/s)
        H_m : float
            เฮดรวม (m)
        efficiency : float, optional
            ประสิทธิภาพปั๊ม, default 0.65 (range 0.5-0.8)

        Returns
        -------
        dict
            ``{Q_m3s, H_m, efficiency, power_W, power_kW, power_HP}``
        """
        if Q_m3s <= 0:
            raise ValueError("Q_m3s ต้องมากกว่า 0")
        if H_m <= 0:
            raise ValueError("H_m ต้องมากกว่า 0")
        if not (0 < efficiency < 1):
            raise ValueError("efficiency ต้องอยู่ระหว่าง 0 ถึง 1")

        power_W = (RHO * G * Q_m3s * H_m) / efficiency
        power_kW = power_W / 1000.0
        power_HP = power_W / 745.7  # 1 HP = 745.7 W

        return {
            "Q_m3s": Q_m3s,
            "H_m": H_m,
            "efficiency": efficiency,
            "power_W": round(power_W, 2),
            "power_kW": round(power_kW, 4),
            "power_HP": round(power_HP, 3),
        }

    @staticmethod
    def recommend_pump(Q_Ls: float, H_m: float) -> dict:
        """แนะนำปั๊มน้ำเชิงพาณิชย์ตามตลาดไทย.

        Parameters
        ----------
        Q_Ls : float
            อัตราการไหล (L/s)
        H_m : float
            เฮดรวม (m)

        Returns
        -------
        dict
            ``{Q_Ls, H_m, pump_type, power_rating, note}``
        """
        if Q_Ls <= 0:
            raise ValueError("Q_Ls ต้องมากกว่า 0")
        if H_m <= 0:
            raise ValueError("H_m ต้องมากกว่า 0")

        best_match = _PUMP_RECOMMENDATIONS[-1]
        for q_low, q_high, h_low, h_high, pump_type, hp_str in _PUMP_RECOMMENDATIONS:
            if q_low <= Q_Ls < q_high and h_low <= H_m < h_high:
                best_match = (q_low, q_high, h_low, h_high, pump_type, hp_str)
                break

        # If no exact match, pick closest by Q
        if best_match == _PUMP_RECOMMENDATIONS[-1]:
            for q_low, q_high, h_low, h_high, pump_type, hp_str in _PUMP_RECOMMENDATIONS:
                if q_low <= Q_Ls < q_high:
                    best_match = (q_low, q_high, h_low, h_high, pump_type, hp_str)
                    break

        _, _, _, _, pump_type, hp_str = best_match

        note = ""
        if H_m > 80:
            note = "เฮดสูง — อาจต้องใช้ปั๊มแบบหลายสเตจหรือปั๊มซับเมอร์ส"
        elif Q_Ls > 10:
            note = "อัตราการไหลสูง — พิจารณาปั๊มแบบขนาน (parallel pumps)"

        return {
            "Q_Ls": Q_Ls,
            "H_m": H_m,
            "pump_type": pump_type,
            "power_rating": hp_str,
            "note": note,
        }
