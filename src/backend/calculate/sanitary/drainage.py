"""Drainage System Design — ระบบระบายน้ำ.

อ้างอิง
-------
UPC 2021 — Chapter 7 (Sanitary Drainage), Chapter 9 (Vents)
UPC Table 7-3 — Drainage Fixture Units (DFU)
UPC Table 7-5 — Horizontal branch pipe sizing from DFU
UPC 708 — Minimum slope requirements
Manning's Formula — Partially full pipe flow capacity
มอก. 336 — ท่อ PVC สำหรับงานระบายน้ำ (แถบสีเทา)
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple


# DFU lookup:  (max_DFU, pipe_size_label)
_DFU_PIPE_TABLE: List[Tuple[int, str]] = [
    (3, "1½\" (40mm)"),
    (6, "2\" (50mm)"),
    (20, "3\" (80mm)"),
    (42, "4\" (100mm)"),
    (160, "6\" (150mm)"),
]

# Vent sizing (UPC Table 9-1 simplified)
_VENT_MIN_SIZES: List[Tuple[int, str]] = [
    (10, "1½\" (40mm)"),
    (24, "2\" (50mm)"),
    (60, "2½\" (65mm)"),
    (120, "3\" (80mm)"),
    (500, "4\" (100mm)"),
]


class DrainageDesign:
    """Drainage System Design — การออกแบบระบบระบายน้ำทิ้ง.

    Covers DFU summation, pipe sizing per UPC Table 7-5, minimum slope
    per UPC 708, Manning's flow capacity for partially full pipes, and
    vent sizing per UPC Chapter 9.
    """

    # Drainage Fixture Units (DFU) — UPC Table 7-3
    DFU: Dict[str, int] = {
        "lavatory": 1,
        "wc_tank": 2,
        "wc_valve": 4,
        "shower": 2,
        "kitchen_sink_domestic": 2,
        "kitchen_sink_commercial": 3,
        "floor_drain": 1,
        "bathtub": 2,
        "washing_machine": 2,
        "urinal_tank": 2,
        "urinal_valve": 4,
    }

    @staticmethod
    def total_dfu(fixtures: Dict[str, int]) -> dict:
        """รวมจำนวน Drainage Fixture Units (DFU) ทั้งหมด.

        Parameters
        ----------
        fixtures : dict
            dict ของ ``{fixture_type: count}``
            ตัวอย่าง: ``{"wc_tank": 3, "lavatory": 3, "shower": 2}``

        Returns
        -------
        dict
            ``{dfu_total, breakdown: [{type, count, dfu_per_unit, subtotal}]}``
        """
        if not fixtures:
            raise ValueError("fixtures ต้องไม่เป็น dict ว่าง")

        total = 0
        breakdown: List[Dict] = []

        for fixture_type, count in fixtures.items():
            if fixture_type not in DrainageDesign.DFU:
                raise KeyError(
                    f"ไม่รู้จัก fixture type '{fixture_type}'. "
                    f"ตัวเลือกที่รองรับ: {list(DrainageDesign.DFU.keys())}"
                )
            if count < 0:
                raise ValueError(f"count สำหรับ {fixture_type} ต้องไม่ติดลบ")

            dfu_per = DrainageDesign.DFU[fixture_type]
            subtotal = dfu_per * count
            total += subtotal
            breakdown.append({
                "type": fixture_type,
                "count": count,
                "dfu_per_unit": dfu_per,
                "subtotal": subtotal,
            })

        return {
            "dfu_total": total,
            "breakdown": breakdown,
        }

    @staticmethod
    def pipe_size_from_dfu(dfu: int) -> dict:
        """เลือกขนาดท่อระบายน้ำแนวนอนจาก DFU รวม (UPC Table 7-5).

        Parameters
        ----------
        dfu : int
            รวม Drainage Fixture Units

        Returns
        -------
        dict
            ``{dfu, pipe_size_label, pipe_size_inch, max_dfu_for_size}``
        """
        if dfu < 0:
            raise ValueError("dfu ต้องไม่ติดลบ")

        selected = _DFU_PIPE_TABLE[-1]  # fallback largest
        for max_dfu, label in _DFU_PIPE_TABLE:
            if dfu <= max_dfu:
                selected = (max_dfu, label)
                break

        # Extract numeric inches from label e.g. "1½\" (40mm)" → 1.5
        inch_str = selected[1].split('"')[0].replace('½', '.5').replace('¼', '.25').replace('¾', '.75')
        try:
            inch_val = float(inch_str)
        except ValueError:
            # Try fractions like 1½
            parts = inch_str.split()
            if len(parts) == 2:
                inch_val = float(parts[0]) + 0.5 if '½' in parts[1] else float(parts[0])
            else:
                inch_val = 1.5  # fallback

        return {
            "dfu": dfu,
            "pipe_size_label": selected[1],
            "pipe_size_inch": inch_val,
            "max_dfu_for_size": selected[0],
        }

    @staticmethod
    def minimum_slope(pipe_size_inches: float) -> dict:
        """คำนวณความลาดเอียงขั้นต่ำของท่อระบายน้ำ (UPC 708).

        * < 3"  → 2%  (1:50)
        * 3"-6" → 1%  (1:100)
        * ≥ 8"  → 0.5% (1:200)

        Parameters
        ----------
        pipe_size_inches : float
            ขนาดท่อ (นิ้ว)

        Returns
        -------
        dict
            ``{pipe_size_inch, slope_percent, slope_ratio, slope_deg}``
        """
        if pipe_size_inches <= 0:
            raise ValueError("pipe_size_inches ต้องมากกว่า 0")

        if pipe_size_inches < 3:
            slope_percent = 2.0
        elif pipe_size_inches < 8:
            slope_percent = 1.0
        else:
            slope_percent = 0.5

        slope_ratio = 100.0 / slope_percent  # e.g. 2% → 1:50
        slope_deg = math.degrees(math.atan(slope_percent / 100.0))

        return {
            "pipe_size_inch": pipe_size_inches,
            "slope_percent": slope_percent,
            "slope_ratio": f"1:{slope_ratio:.0f}",
            "slope_deg": round(slope_deg, 2),
        }

    @staticmethod
    def manning_flow_capacity(
        d_m: float,
        slope: float,
        n: float = 0.009,
        fill_ratio: float = 0.5,
    ) -> dict:
        """คำนวณความสามารถในการระบายน้ำด้วย Manning's Formula (ท่อไหลไม่เต็ม).

        ``Q = (1/n) × A × R^(2/3) × S^(1/2)``

        สำหรับท่อกลมไหลไม่เต็ม:
        - θ = 2 × arccos(1 - 2 × fill_ratio)
        - A = d²/8 × (θ - sin(θ))
        - P = d/2 × θ
        - R = A/P

        Parameters
        ----------
        d_m : float
            เส้นผ่านศูนย์กลางท่อ (m)
        slope : float
            ความลาดเอียง (m/m)
        n : float, optional
            Manning's roughness coefficient, default 0.009 (PVC)
            PVC=0.009, concrete=0.013, cast iron=0.011
        fill_ratio : float, optional
            อัตราส่วนความลึกน้ำต่อเส้นผ่านศูนย์กลาง (d/D), default 0.5

        Returns
        -------
        dict
            ``{d_mm, slope, n, fill_ratio, theta_rad, A_m2, P_m, R_m,
               Q_m3s, Q_Ls, velocity_ms}``
        """
        if d_m <= 0:
            raise ValueError("d_m ต้องมากกว่า 0")
        if slope <= 0:
            raise ValueError("slope ต้องมากกว่า 0")
        if n <= 0:
            raise ValueError("n ต้องมากกว่า 0")
        if not (0 < fill_ratio <= 1):
            raise ValueError("fill_ratio ต้องอยู่ระหว่าง 0 ถึง 1")

        # Angle of wetted perimeter (radians)
        theta = 2.0 * math.acos(1.0 - 2.0 * fill_ratio)

        # Cross-sectional flow area
        A = (d_m ** 2 / 8.0) * (theta - math.sin(theta))

        # Wetted perimeter
        P = d_m / 2.0 * theta

        # Hydraulic radius
        R = A / P if P > 0 else 0.0

        # Manning's Equation
        Q_m3s = (1.0 / n) * A * (R ** (2.0 / 3.0)) * math.sqrt(slope)
        Q_Ls = Q_m3s * 1000.0

        velocity_ms = Q_m3s / A if A > 0 else 0.0

        return {
            "d_mm": round(d_m * 1000.0, 1),
            "slope": slope,
            "n": n,
            "fill_ratio": fill_ratio,
            "theta_rad": round(theta, 4),
            "theta_deg": round(math.degrees(theta), 2),
            "A_m2": round(A, 6),
            "P_m": round(P, 6),
            "R_m": round(R, 6),
            "Q_m3s": round(Q_m3s, 6),
            "Q_Ls": round(Q_Ls, 4),
            "velocity_ms": round(velocity_ms, 3),
        }

    @staticmethod
    def vent_pipe_size(dfu_served: int) -> dict:
        """ขนาดท่อระบายอากาศ (Vent) ขั้นต่ำตาม DFU (UPC Table 9-1 simplified).

        Parameters
        ----------
        dfu_served : int
            จำนวน DFU ที่ท่อ vent นี้ให้บริการ

        Returns
        -------
        dict
            ``{dfu_served, vent_size_label, vent_size_inch}``
        """
        if dfu_served < 0:
            raise ValueError("dfu_served ต้องไม่ติดลบ")

        selected = _VENT_MIN_SIZES[-1]
        for max_dfu, label in _VENT_MIN_SIZES:
            if dfu_served <= max_dfu:
                selected = (max_dfu, label)
                break

        inch_str = selected[1].split('"')[0].replace('½', '.5').replace('¼', '.25').replace('¾', '.75')
        try:
            inch_val = float(inch_str)
        except ValueError:
            inch_val = 1.5

        return {
            "dfu_served": dfu_served,
            "vent_size_label": selected[1],
            "vent_size_inch": inch_val,
        }

    @staticmethod
    def trap_arm_max_length(pipe_diameter_inches: float, slope: float = 0.25) -> dict:
        """ความยาวสูงสุดของ Trap Arm ก่อนต้องมี Vent.

        ``L_max = pipe_diameter_inches × 48 × (0.25 / slope)``

        UPC: vent distance from trap ≤ pipe_diameter × 48 (สำหรับ slope ¼"/ft)

        Parameters
        ----------
        pipe_diameter_inches : float
            เส้นผ่านศูนย์กลางท่อ (นิ้ว)
        slope : float, optional
            ความลาดเอียง (inch/ft), default 0.25 (¼" per foot)

        Returns
        -------
        dict
            ``{pipe_diameter_inch, slope_inch_per_ft, max_length_inch, max_length_mm}``
        """
        if pipe_diameter_inches <= 0:
            raise ValueError("pipe_diameter_inches ต้องมากกว่า 0")
        if slope <= 0:
            raise ValueError("slope ต้องมากกว่า 0")

        max_length_inch = pipe_diameter_inches * 48.0 * (0.25 / slope)
        max_length_mm = max_length_inch * 25.4

        return {
            "pipe_diameter_inch": pipe_diameter_inches,
            "slope_inch_per_ft": slope,
            "max_length_inch": round(max_length_inch, 2),
            "max_length_mm": round(max_length_mm, 1),
        }
