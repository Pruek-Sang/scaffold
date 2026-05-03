"""Storm Water Drainage — ระบบระบายน้ำฝน.

อ้างอิง
-------
Rational Method — Q = C × I × A
Thai Meteorological Department — Rainfall intensity data
UPC Chapter 11 — Storm Drainage
"""

from __future__ import annotations

import math
from typing import Dict


class RainwaterDrainage:
    """Storm Water Drainage Design — การออกแบบระบบระบายน้ำฝน.

    Uses the Rational Method for runoff estimation, roof drain capacity
    formula, gutter sizing, and downspout count determination based on
    typical Thai rainfall data.
    """

    # Rainfall intensity (mm/hr) — Bangkok & Central Thailand
    RAINFALL: Dict[str, float] = {
        "bangkok_2yr": 110.0,
        "bangkok_5yr": 140.0,
        "bangkok_10yr": 160.0,
    }

    # Runoff coefficients
    RUNOFF: Dict[str, float] = {
        "roof": 0.95,
        "concrete": 0.85,
        "lawn": 0.35,
        "urban_avg": 0.50,
    }

    @staticmethod
    def runoff_flow(C: float, I_mm_hr: float, A_m2: float) -> dict:
        """คำนวณน้ำฝนไหลบ่า (Stormwater Runoff) ด้วย Rational Method.

        ``Q = C × I × A × 0.00278`` (L/s)

        Parameters
        ----------
        C : float
            สัมประสิทธิ์การไหลบ่า (Runoff coefficient)
            หลังคา=0.95, คอนกรีต=0.85, สนามหญ้า=0.35, เฉลี่ยเขตเมือง=0.50
        I_mm_hr : float
            ความเข้มฝน (mm/hr)
        A_m2 : float
            พื้นที่รับน้ำ (m²)

        Returns
        -------
        dict
            ``{C, I_mm_hr, A_m2, Q_Ls, Q_L_min, Q_m3s}``
        """
        if C <= 0 or C > 1:
            raise ValueError("C ต้องอยู่ระหว่าง 0 ถึง 1")
        if I_mm_hr <= 0:
            raise ValueError("I_mm_hr ต้องมากกว่า 0")
        if A_m2 <= 0:
            raise ValueError("A_m2 ต้องมากกว่า 0")

        Q_Ls = C * I_mm_hr * A_m2 * 0.00278
        Q_L_min = Q_Ls * 60.0
        Q_m3s = Q_Ls / 1000.0

        return {
            "C": C,
            "I_mm_hr": I_mm_hr,
            "A_m2": A_m2,
            "Q_Ls": round(Q_Ls, 4),
            "Q_L_min": round(Q_L_min, 3),
            "Q_m3s": round(Q_m3s, 6),
        }

    @staticmethod
    def roof_drain_capacity(d_mm: float, head_mm: float = 50.0) -> dict:
        """คำนวณความสามารถในการระบายน้ำของท่อระบายน้ำฝนแนวตั้ง.

        ``Q = 27.8 × d² × √h`` (L/s)

        Parameters
        ----------
        d_mm : float
            เส้นผ่านศูนย์กลางท่อ (mm)
        head_mm : float, optional
            ความสูงของน้ำเหนือท่อ (mm), default 50

        Returns
        -------
        dict
            ``{d_mm, head_mm, Q_capacity_Ls}``
        """
        if d_mm <= 0:
            raise ValueError("d_mm ต้องมากกว่า 0")
        if head_mm <= 0:
            raise ValueError("head_mm ต้องมากกว่า 0")

        d_m = d_mm / 1000.0
        h_m = head_mm / 1000.0
        q_capacity_Ls = 27.8 * d_m ** 2 * math.sqrt(h_m)

        return {
            "d_mm": d_mm,
            "head_mm": head_mm,
            "Q_capacity_Ls": round(q_capacity_Ls, 4),
        }

    @staticmethod
    def gutter_size(Q_Ls: float, V_max: float = 0.9) -> dict:
        """คำนวณขนาดรางน้ำฝน (Gutter) ที่ต้องการ.

        ``A_gutter = Q / V``

        Parameters
        ----------
        Q_Ls : float
            อัตราการไหล (L/s)
        V_max : float, optional
            ความเร็วน้ำสูงสุดที่ยอมรับได้ (m/s), default 0.9

        Returns
        -------
        dict
            ``{Q_Ls, V_max_ms, required_area_m2, required_area_mm2,
               suggested_width_mm, suggested_depth_mm}``
        """
        if Q_Ls <= 0:
            raise ValueError("Q_Ls ต้องมากกว่า 0")
        if V_max <= 0:
            raise ValueError("V_max ต้องมากกว่า 0")

        Q_m3s = Q_Ls / 1000.0
        area_m2 = Q_m3s / V_max
        area_mm2 = area_m2 * 1_000_000

        # Assume rectangular gutter: depth ≈ width × 0.6 (typical ratio)
        # width = sqrt(area / 0.6)
        depth_ratio = 0.6
        width_mm = math.sqrt(area_mm2 / depth_ratio)
        depth_mm = width_mm * depth_ratio

        # Round up to practical sizes
        width_mm = math.ceil(width_mm / 10.0) * 10
        depth_mm = math.ceil(depth_mm / 10.0) * 10

        return {
            "Q_Ls": Q_Ls,
            "V_max_ms": V_max,
            "required_area_m2": round(area_m2, 6),
            "required_area_mm2": round(area_mm2, 1),
            "suggested_width_mm": int(width_mm),
            "suggested_depth_mm": int(depth_mm),
        }

    @staticmethod
    def downspout_count(
        roof_area_m2: float,
        intensity_mm_hr: float = 140.0,
        downspout_diameter_mm: float = 100.0,
        head_mm: float = 50.0,
    ) -> dict:
        """คำนวณจำนวนท่อระบายน้ำฝน (Downspout) ที่ต้องการ.

        จำนวน = ceil(Q_total / Q_per_downspout)

        Parameters
        ----------
        roof_area_m2 : float
            พื้นที่หลังคา (m²)
        intensity_mm_hr : float, optional
            ความเข้มฝนออกแบบ (mm/hr), default 140.0 (5-year storm)
        downspout_diameter_mm : float, optional
            เส้นผ่านศูนย์กลางท่อระบายน้ำฝน (mm), default 100
        head_mm : float, optional
            ความสูงของน้ำเหนือท่อ (mm), default 50

        Returns
        -------
        dict
            ``{roof_area_m2, intensity_mm_hr, total_flow_Ls,
               per_downspout_Ls, downspout_diameter_mm, required_count}``
        """
        if roof_area_m2 <= 0:
            raise ValueError("roof_area_m2 ต้องมากกว่า 0")
        if intensity_mm_hr <= 0:
            raise ValueError("intensity_mm_hr ต้องมากกว่า 0")
        if downspout_diameter_mm <= 0:
            raise ValueError("downspout_diameter_mm ต้องมากกว่า 0")

        # Total runoff from roof (C = 0.95)
        runoff = RainwaterDrainage.runoff_flow(0.95, intensity_mm_hr, roof_area_m2)
        total_Q_Ls = runoff["Q_Ls"]

        # Capacity per downspout
        cap = RainwaterDrainage.roof_drain_capacity(downspout_diameter_mm, head_mm)
        per_downspout_Ls = cap["Q_capacity_Ls"]

        required_count = max(1, math.ceil(total_Q_Ls / per_downspout_Ls))

        return {
            "roof_area_m2": roof_area_m2,
            "intensity_mm_hr": intensity_mm_hr,
            "total_flow_Ls": round(total_Q_Ls, 4),
            "per_downspout_Ls": round(per_downspout_Ls, 4),
            "downspout_diameter_mm": downspout_diameter_mm,
            "required_count": required_count,
        }
