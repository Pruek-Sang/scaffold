"""Water Supply System Design — ระบบประปา.

อ้างอิง
-------
ASPE Plumbing Design Handbook
UPC Appendix A — Water Supply Fixture Units
มอก. 17 — ท่อ PVC สำหรับน้ำดื่ม (Class 5 / 8.5 / 13.5)
วสท. 2001 — มาตรฐานการติดตั้งประปา
"""

from __future__ import annotations

import math
from typing import Dict, List


# ---------------------------------------------------------------------------
# Internal helpers — Thai PVC pipe dimensions (มอก. 17)
# ---------------------------------------------------------------------------
_PVC_CLASSES: List[Dict] = [
    {"class": "Class 5", "pressure_MPa": 0.5, "label": "แถบสีน้ำเงิน — Class 5 (0.5 MPa)"},
    {"class": "Class 8.5", "pressure_MPa": 0.85, "label": "แถบสีน้ำเงิน — Class 8.5 (0.85 MPa)"},
    {"class": "Class 13.5", "pressure_MPa": 1.35, "label": "แถบสีน้ำเงิน — Class 13.5 (1.35 MPa)"},
]

# Nominal size → (OD_mm, ID_class5_mm, ID_class85_mm, ID_class135_mm)
_PVC_DIMENSIONS: Dict[str, tuple] = {
    "½\" (15mm)":  (21.5, 18.0, 17.0, 15.8),
    "¾\" (20mm)":  (26.8, 22.8, 21.6, 20.2),
    "1\" (25mm)":  (33.6, 29.0, 27.6, 26.0),
    "1½\" (40mm)": (48.4, 42.6, 40.8, 38.8),
    "2\" (50mm)":  (60.5, 53.6, 51.4, 49.0),
    "3\" (80mm)":  (89.1, 80.0, 77.0, 73.6),
    "4\" (100mm)": (114.3, 103.2, 99.4, 95.2),
}


class WaterSupply:
    """Water Supply System Design — การออกแบบระบบประปา.

    Uses the Fixture Unit method (Hunter's Curve approximation) for
    demand estimation and Hazen-Williams for pipe sizing.
    """

    # Water Supply Fixture Units (WSFU) — UPC Appendix A
    WSFU: Dict[str, float] = {
        "lavatory_private": 1.0,
        "lavatory_public": 1.5,
        "wc_tank": 2.5,
        "wc_flush_valve": 5.0,
        "shower_private": 1.5,
        "shower_public": 3.0,
        "kitchen_sink": 1.5,
        "bathtub": 2.0,
        "hose_bibb": 2.5,
        "washing_machine": 2.0,
        "urinal_tank": 2.0,
        "urinal_valve": 4.0,
    }

    # Velocity limits (UPC)
    VELOCITY_MAX: float = 2.4  # m/s
    VELOCITY_OPTIMAL_MIN: float = 1.2  # m/s
    VELOCITY_OPTIMAL_MAX: float = 1.8  # m/s
    VELOCITY_MIN: float = 0.6  # m/s

    @staticmethod
    def daily_demand(persons: int, demand_per_person: float = 200.0) -> float:
        """คำนวณปริมาณน้ำใช้เฉลี่ยต่อวัน (Q_day).

        ``Q_day = persons × demand_per_person`` (L/day)

        Parameters
        ----------
        persons : int
            จำนวนผู้ใช้น้ำ (Number of occupants)
        demand_per_person : float, optional
            ปริมาณน้ำต่อคนต่อวัน, default 200 L/person/day ตามมาตรฐานที่อยู่อาศัยไทย

        Returns
        -------
        float
            ปริมาณน้ำใช้เฉลี่ยต่อวัน (L/day)

        References
        ----------
        วสท. 2001 — Residential demand 200 L/person/day
        ASPE — Basic method for domestic water demand
        """
        if persons < 1:
            raise ValueError("persons ต้องมีค่าอย่างน้อย 1")
        if demand_per_person <= 0:
            raise ValueError("demand_per_person ต้องมากกว่า 0")
        return float(persons) * demand_per_person

    @staticmethod
    def peak_flow(daily_demand_L: float, peak_factor: float = 3.0) -> dict:
        """คำนวณปริมาณน้ำใช้สูงสุดในชั่วโมงเร่งด่วน (Q_peak).

        ``Q_peak = Q_day × PF`` (L/day)  converted to L/s

        Parameters
        ----------
        daily_demand_L : float
            ปริมาณน้ำใช้ต่อวัน (L/day)
        peak_factor : float, optional
            Peak factor (PF), default 3.0
            Residential: 2.5-4.0, Commercial: 1.5-2.5

        Returns
        -------
        dict
            ``{Q_day_L_day, peak_factor, Q_peak_L_day, Q_peak_L_s}``
        """
        if daily_demand_L <= 0:
            raise ValueError("daily_demand_L ต้องมากกว่า 0")
        if peak_factor <= 0:
            raise ValueError("peak_factor ต้องมากกว่า 0")

        q_peak_L_day = daily_demand_L * peak_factor
        q_peak_L_s = q_peak_L_day / (24 * 3600)
        return {
            "Q_day_L_day": round(daily_demand_L, 2),
            "peak_factor": peak_factor,
            "Q_peak_L_day": round(q_peak_L_day, 2),
            "Q_peak_L_s": round(q_peak_L_s, 4),
        }

    @staticmethod
    def fixture_units_to_flow(wsfu_total: float) -> dict:
        """แปลง WSFU รวมเป็นอัตราการไหล โดยใช้ Hunter's Curve approximation.

        ``Q_gpm = 0.175 × √(WSFU - 1) + 0.2``  (for WSFU > 2)
        ถ้า WSFU ≤ 2 ใช้ simplified: ``Q_gpm = WSFU × 0.5``

        Parameters
        ----------
        wsfu_total : float
            ผลรวม Water Supply Fixture Units

        Returns
        -------
        dict
            ``{WSFU_total, Q_gpm, Q_Ls, method}``
        """
        if wsfu_total < 0:
            raise ValueError("wsfu_total ต้องไม่ติดลบ")

        if wsfu_total > 2:
            q_gpm = 0.175 * math.sqrt(wsfu_total - 1) + 0.2
            method = "Hunter's Curve"
        else:
            q_gpm = wsfu_total * 0.5
            method = "Simplified (WSFU ≤ 2)"

        q_Ls = q_gpm * 0.06309  # 1 GPM = 0.06309 L/s

        return {
            "WSFU_total": round(wsfu_total, 2),
            "Q_gpm": round(q_gpm, 4),
            "Q_Ls": round(q_Ls, 4),
            "method": method,
        }

    @staticmethod
    def pipe_diameter_hazen_williams(
        Q_Ls: float,
        L_m: float,
        hf_allowable_m: float = 2.0,
        C: float = 150,
    ) -> dict:
        """คำนวณขนาดเส้นผ่านศูนย์กลางท่อขั้นต่ำด้วย Hazen-Williams.

        ``d_min = (10.67 × Q¹·⁸⁵² / ((hf_allowable / L) × C¹·⁸⁵²))^(1/4.87)``

        Parameters
        ----------
        Q_Ls : float
            อัตราการไหล (L/s)
        L_m : float
            ความยาวท่อ (m)
        hf_allowable_m : float, optional
            ความดันสูญเสียที่ยอมรับได้ (m), default 2.0
        C : float, optional
            สัมประสิทธิ์ Hazen-Williams, PVC=150, Steel=100-120, Copper=130-140

        Returns
        -------
        dict
            ``{d_min_mm, d_min_inch, velocity_ms, actual_hf_m, Q_m3s, C}``
        """
        if Q_Ls <= 0:
            raise ValueError("Q_Ls ต้องมากกว่า 0")
        if L_m <= 0:
            raise ValueError("L_m ต้องมากกว่า 0")
        if hf_allowable_m <= 0:
            raise ValueError("hf_allowable_m ต้องมากกว่า 0")
        if C <= 0:
            raise ValueError("C ต้องมากกว่า 0")

        Q_m3s = Q_Ls / 1000.0
        S = hf_allowable_m / L_m  # hydraulic gradient

        # d_min in metres
        d_min_m = (10.67 * Q_m3s ** 1.852 / (S * C ** 1.852)) ** (1.0 / 4.87)
        d_min_mm = d_min_m * 1000.0
        d_min_inch = d_min_mm / 25.4

        # Actual velocity at this diameter (full pipe)
        A = math.pi * d_min_m ** 2 / 4.0
        velocity_ms = Q_m3s / A if A > 0 else 0.0

        # Actual head loss over full length using the same formula
        actual_hf_m = 10.67 * L_m * Q_m3s ** 1.852 / (C ** 1.852 * d_min_m ** 4.87)

        return {
            "d_min_mm": round(d_min_mm, 2),
            "d_min_inch": round(d_min_inch, 2),
            "velocity_ms": round(velocity_ms, 3),
            "actual_hf_m": round(actual_hf_m, 3),
            "Q_m3s": Q_m3s,
            "C": C,
        }

    @staticmethod
    def velocity_check(Q_Ls: float, d_mm: float) -> dict:
        """ตรวจสอบความเร็วน้ำในท่อ เทียบกับเกณฑ์ UPC.

        ``V = Q / A``

        Parameters
        ----------
        Q_Ls : float
            อัตราการไหล (L/s)
        d_mm : float
            เส้นผ่านศูนย์กลางท่อ (mm)

        Returns
        -------
        dict
            ``{velocity_ms, status, max_ms, min_ms, optimal_range}``
        """
        if Q_Ls <= 0:
            raise ValueError("Q_Ls ต้องมากกว่า 0")
        if d_mm <= 0:
            raise ValueError("d_mm ต้องมากกว่า 0")

        Q_m3s = Q_Ls / 1000.0
        d_m = d_mm / 1000.0
        A = math.pi * d_m ** 2 / 4.0
        velocity_ms = Q_m3s / A if A > 0 else 0.0

        if velocity_ms > WaterSupply.VELOCITY_MAX:
            status = "เกินค่าสูงสุด — เสียงดัง / กัดกร่อน (Exceeds max — noise / erosion)"
        elif velocity_ms > WaterSupply.VELOCITY_OPTIMAL_MAX:
            status = "สูงกว่าเกณฑ์เหมาะสม แต่ยังยอมรับได้ (Above optimal, acceptable)"
        elif velocity_ms >= WaterSupply.VELOCITY_OPTIMAL_MIN:
            status = "อยู่ในเกณฑ์เหมาะสม (Optimal range)"
        elif velocity_ms >= WaterSupply.VELOCITY_MIN:
            status = "ต่ำกว่าเกณฑ์เหมาะสม แต่ยังยอมรับได้ (Below optimal, acceptable)"
        else:
            status = "ต่ำกว่าค่าต่ำสุด — เสี่ยงตะกอนตก (Below min — sedimentation risk)"

        return {
            "velocity_ms": round(velocity_ms, 3),
            "status": status,
            "max_ms": WaterSupply.VELOCITY_MAX,
            "min_ms": WaterSupply.VELOCITY_MIN,
            "optimal_range": (WaterSupply.VELOCITY_OPTIMAL_MIN, WaterSupply.VELOCITY_OPTIMAL_MAX),
        }

    @staticmethod
    def pvc_pipe_class(pressure_required_MPa: float) -> dict:
        """เลือก Class ท่อ PVC ตาม มอก. 17 จากความดันใช้งานที่ต้องการ.

        Parameters
        ----------
        pressure_required_MPa : float
            ความดันใช้งานที่ต้องการ (MPa)

        Returns
        -------
        dict
            ``{required_pressure_MPa, selected_class, working_pressure_MPa, description}``
        """
        if pressure_required_MPa <= 0:
            raise ValueError("pressure_required_MPa ต้องมากกว่า 0")

        selected = _PVC_CLASSES[0]
        for cls in _PVC_CLASSES:
            if cls["pressure_MPa"] >= pressure_required_MPa:
                selected = cls
                break

        return {
            "required_pressure_MPa": pressure_required_MPa,
            "selected_class": selected["class"],
            "working_pressure_MPa": selected["pressure_MPa"],
            "description": selected["label"],
        }

    @staticmethod
    def recommend_nominal_size(required_d_mm: float) -> str:
        """แนะนำขนาดระบุของท่อ PVC ที่ใกล้เคียงจาก มอก. 17.

        Parameters
        ----------
        required_d_mm : float
            เส้นผ่านศูนย์กลางภายในที่ต้องการ (mm)

        Returns
        -------
        str
            ขนาดระบุ เช่น ``"1½\" (40mm)"``
        """
        best = list(_PVC_DIMENSIONS.keys())[0]
        for name in _PVC_DIMENSIONS:
            # Use Class 5 ID as reference (largest bore)
            if _PVC_DIMENSIONS[name][1] >= required_d_mm:
                best = name
                break
        return best
