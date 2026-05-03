"""Septic Tank & Soakaway Design — ระบบบำบัดน้ำเสีย.

อ้างอิง
-------
Thai Building Code — ข้อกำหนดถังบำบัดน้ำเสีย
มอก. 136 — ปูนซีเมนต์สำหรับงานบ่อบำบัดน้ำเสีย
UPC 1014 — Grease trap sizing
วสท. 2001 — มาตรฐานระบบบำบัดน้ำเสีย
"""

from __future__ import annotations

import math
from typing import Dict, List


class SepticSystem:
    """Septic Tank & Soakaway Design — การออกแบบถังบำบัดน้ำเสียและบ่อซึม.

    Covers tank volume (Thai Building Code), tank dimensions (L:W ratio,
    liquid depth, freeboard), soakaway trench/pit sizing based on soil
    percolation rate, and grease trap sizing per UPC 1014.
    """

    # Sludge accumulation rate (Thailand)
    SLUDGE_RATE_L_PER_PERSON_YEAR: float = 30.0

    # Soil percolation rates (L/m²/day) — Thai typical
    SOIL_TYPES: Dict[str, float] = {
        "sandy": 60.0,
        "sandy_loam": 32.5,
        "clay_loam": 20.0,
        "bangkok_clay": 12.5,
    }

    @staticmethod
    def tank_volume(
        persons: int,
        retention_days: float = 1.5,
        desludge_years: float = 3.0,
    ) -> dict:
        """คำนวณปริมาตรถังบำบัดน้ำเสีย (Septic Tank).

        ``V = 1.5 × Q_day × t + N × S × T``

        โดย:
        - Q_day = persons × 200 L/person/day
        - t = retention time (วัน)
        - N = จำนวนผู้ใช้
        - S = อัตราสะสมตะกอน = 30 L/person/year (Thailand)
        - T = ระยะเวลาขุดลอก (ปี)

        Parameters
        ----------
        persons : int
            จำนวนผู้ใช้ (Number of users)
        retention_days : float, optional
            ระยะเวลากักเก็บ (วัน), default 1.5 (residential)
        desludge_years : float, optional
            ระยะเวลาขุดลอก (ปี), default 3.0

        Returns
        -------
        dict
            ``{persons, Q_day_L, retention_days, sludge_volume_L,
               tank_volume_L, tank_volume_m3, min_size_note}``
        """
        if persons < 1:
            raise ValueError("persons ต้องมีค่าอย่างน้อย 1")
        if retention_days <= 0:
            raise ValueError("retention_days ต้องมากกว่า 0")
        if desludge_years <= 0:
            raise ValueError("desludge_years ต้องมากกว่า 0")

        q_day_L = float(persons) * 200.0
        liquid_volume_L = 1.5 * q_day_L * retention_days
        sludge_volume_L = float(persons) * SepticSystem.SLUDGE_RATE_L_PER_PERSON_YEAR * desludge_years
        tank_volume_L = liquid_volume_L + sludge_volume_L
        tank_volume_m3 = tank_volume_L / 1000.0

        # Minimum size check (Thai Building Code)
        min_note: str = ""
        if persons < 10 and tank_volume_L < 1000:
            min_note = "ต่ำกว่าขนาดต่ำสุด — แนะนำอย่างน้อย 1,000 L สำหรับบ้านพักอาศัย < 10 คน"
        elif persons < 20 and tank_volume_L < 2000:
            min_note = "ต่ำกว่าขนาดต่ำสุด — แนะนำอย่างน้อย 2,000 L สำหรับบ้านพักอาศัย 10-20 คน"

        return {
            "persons": persons,
            "Q_day_L": round(q_day_L, 1),
            "retention_days": retention_days,
            "liquid_volume_L": round(liquid_volume_L, 1),
            "sludge_volume_L": round(sludge_volume_L, 1),
            "tank_volume_L": round(tank_volume_L, 1),
            "tank_volume_m3": round(tank_volume_m3, 2),
            "min_size_note": min_note if min_note else "OK",
        }

    @staticmethod
    def tank_dimensions(volume_L: float) -> dict:
        """แนะนำขนาดถังบำบัดน้ำเสียตามปริมาตร.

        L:W ratio = 2:1 to 4:1
        Liquid depth = 1.2-1.8 m
        Freeboard = 0.3 m

        Parameters
        ----------
        volume_L : float
            ปริมาตรถัง (L)

        Returns
        -------
        dict
            ``{volume_L, volume_m3, suggested_L_m, suggested_W_m,
               liquid_depth_m, freeboard_m, total_depth_m, lw_ratio}``
        """
        if volume_L <= 0:
            raise ValueError("volume_L ต้องมากกว่า 0")

        volume_m3 = volume_L / 1000.0

        # Assume liquid depth = 1.5m (mid-range), L:W = 3:1 (mid-range)
        liquid_depth_m = 1.5
        freeboard_m = 0.3
        total_depth_m = liquid_depth_m + freeboard_m

        area_m2 = volume_m3 / liquid_depth_m
        lw_ratio = 3.0
        w_m = math.sqrt(area_m2 / lw_ratio)
        l_m = lw_ratio * w_m

        return {
            "volume_L": round(volume_L, 1),
            "volume_m3": round(volume_m3, 2),
            "suggested_L_m": round(l_m, 2),
            "suggested_W_m": round(w_m, 2),
            "liquid_depth_m": liquid_depth_m,
            "freeboard_m": freeboard_m,
            "total_depth_m": total_depth_m,
            "lw_ratio": lw_ratio,
        }

    @staticmethod
    def soakaway_trench(
        flow_L_day: float,
        percolation_rate: float = 25.0,
        trench_width_m: float = 0.6,
        max_trench_length_m: float = 30.0,
    ) -> dict:
        """ออกแบบบ่อซึมแบบร่อง (Soakaway Trench / Leach Field).

        ``L_total = Q_day / (percolation_rate × width)``

        Parameters
        ----------
        flow_L_day : float
            ปริมาณน้ำเสียต่อวัน (L/day)
        percolation_rate : float, optional
            อัตราการซึมของดิน (L/m²/day), default 25.0 (sandy loam)
        trench_width_m : float, optional
            ความกว้างร่อง (m), default 0.6
        max_trench_length_m : float, optional
            ความยาวร่องสูงสุดต่อร่อง (m), default 30.0

        Returns
        -------
        dict
            ``{flow_L_day, percolation_rate, trench_width_m,
               total_trench_length_m, number_of_trenches,
               trench_length_per_trench_m}``
        """
        if flow_L_day <= 0:
            raise ValueError("flow_L_day ต้องมากกว่า 0")
        if percolation_rate <= 0:
            raise ValueError("percolation_rate ต้องมากกว่า 0")
        if trench_width_m <= 0:
            raise ValueError("trench_width_m ต้องมากกว่า 0")

        total_length_m = flow_L_day / (percolation_rate * trench_width_m)
        num_trenches = max(1, math.ceil(total_length_m / max_trench_length_m))
        length_per_trench_m = total_length_m / num_trenches

        return {
            "flow_L_day": round(flow_L_day, 1),
            "percolation_rate": percolation_rate,
            "trench_width_m": trench_width_m,
            "total_trench_length_m": round(total_length_m, 2),
            "number_of_trenches": num_trenches,
            "trench_length_per_trench_m": round(length_per_trench_m, 2),
        }

    @staticmethod
    def soakaway_pit(
        flow_L_day: float,
        percolation_rate: float = 15.0,
        max_depth_m: float = 3.0,
        min_diameter_m: float = 1.0,
    ) -> dict:
        """ออกแบบบ่อซึม (Soakaway Pit).

        ``V_pit = Q_day / percolation_rate``

        Parameters
        ----------
        flow_L_day : float
            ปริมาณน้ำเสียต่อวัน (L/day)
        percolation_rate : float, optional
            อัตราการซึมของดิน (L/m²/day), default 15.0 (clay loam / Bangkok clay)
        max_depth_m : float, optional
            ความลึกสูงสุด (m), default 3.0
        min_diameter_m : float, optional
            เส้นผ่านศูนย์กลางขั้นต่ำ (m), default 1.0

        Returns
        -------
        dict
            ``{flow_L_day, percolation_rate, pit_volume_m3,
               pit_diameter_m, pit_depth_m}``
        """
        if flow_L_day <= 0:
            raise ValueError("flow_L_day ต้องมากกว่า 0")
        if percolation_rate <= 0:
            raise ValueError("percolation_rate ต้องมากกว่า 0")

        pit_volume_m3 = flow_L_day / percolation_rate / 1000.0

        # Assume depth = min(max_depth_m, pit_volume_m3 / (π × (min_diameter_m/2)²))
        base_area = math.pi * (min_diameter_m / 2.0) ** 2
        depth_m = min(max_depth_m, pit_volume_m3 / base_area)
        diameter_m = min_diameter_m

        # If depth > max_depth_m, widen the diameter
        if depth_m >= max_depth_m:
            depth_m = max_depth_m
            diameter_m = math.sqrt(pit_volume_m3 / (max_depth_m * math.pi / 4.0))
            # Round up to nearest 0.25m
            diameter_m = math.ceil(diameter_m * 4.0) / 4.0

        return {
            "flow_L_day": round(flow_L_day, 1),
            "percolation_rate": percolation_rate,
            "pit_volume_m3": round(pit_volume_m3, 2),
            "pit_diameter_m": round(diameter_m, 2),
            "pit_depth_m": round(depth_m, 2),
        }

    @staticmethod
    def grease_trap(
        peak_flow_L_min: float,
        retention_min: float = 15.0,
        type: str = "restaurant",
    ) -> dict:
        """ออกแบบบ่อดักไขมัน (Grease Trap) ตาม UPC 1014.

        ``V = Q_peak × t × 1.25``

        Parameters
        ----------
        peak_flow_L_min : float
            อัตราการไหลสูงสุด (L/min)
        retention_min : float, optional
            เวลากักเก็บ (min), default 15 (restaurant)
        type : str, optional
            ประเภท, default "restaurant" — "residential", "restaurant", "large_commercial"

        Returns
        -------
        dict
            ``{peak_flow_L_min, retention_min, type, volume_L,
               volume_gal, min_size_note}``
        """
        if peak_flow_L_min <= 0:
            raise ValueError("peak_flow_L_min ต้องมากกว่า 0")
        if retention_min <= 0:
            raise ValueError("retention_min ต้องมากกว่า 0")

        volume_L = peak_flow_L_min * retention_min * 1.25
        volume_gal = volume_L / 3.785

        # Minimum size check
        min_note: str = ""
        min_by_type = {"residential": 20, "restaurant": 190, "large_commercial": 500}
        min_L = min_by_type.get(type, 20)
        if volume_L < min_L:
            min_note = f"ต่ำกว่าขนาดต่ำสุดสำหรับ {type} — แนะนำอย่างน้อย {min_L} L ({round(min_L/3.785, 1)} gal)"

        return {
            "peak_flow_L_min": peak_flow_L_min,
            "retention_min": retention_min,
            "type": type,
            "volume_L": round(volume_L, 1),
            "volume_gal": round(volume_gal, 1),
            "min_size_note": min_note if min_note else "OK",
        }
