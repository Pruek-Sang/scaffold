"""Water Storage Tank Design — ถังเก็บน้ำ.

Thai Building Code: minimum 1000 L for residential.
Designed for both domestic cold-water storage and fire reserve.

References:
    วสท. 2001 — มาตรฐานการติดตั้งประปาสำหรับประเทศไทย
    ASPE Plumbing Design Handbook — Chapter 4: Water Storage
    NFPA 22 — Water Tanks for Fire Protection (fire reserve guideline)
    มอก. 17 — ท่อ PVC สำหรับน้ำดื่ม (inlet/outlet/overflow pipe sizing)
    CPAC / SCG — แนะนำถังน้ำคอนกรีตเสริมเหล็กสำหรับบ้านพักอาศัย
"""

from __future__ import annotations

import math
import logging
from typing import Dict, List, Tuple

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────────────
#  Internal data — standard tank sizes (Thai market)
# ──────────────────────────────────────────────────────────────────────────────

_STANDARD_TANKS: List[Dict] = [
    {"volume_L": 500, "type": "cylindrical_vertical", "diameter_m": 0.80, "height_m": 1.20, "material": "stainless_steel"},
    {"volume_L": 1000, "type": "cylindrical_vertical", "diameter_m": 1.00, "height_m": 1.50, "material": "stainless_steel"},
    {"volume_L": 1500, "type": "cylindrical_vertical", "diameter_m": 1.10, "height_m": 1.70, "material": "stainless_steel"},
    {"volume_L": 2000, "type": "cylindrical_vertical", "diameter_m": 1.20, "height_m": 1.90, "material": "stainless_steel"},
    {"volume_L": 3000, "type": "cylindrical_vertical", "diameter_m": 1.40, "height_m": 2.10, "material": "stainless_steel"},
    {"volume_L": 5000, "type": "cylindrical_vertical", "diameter_m": 1.60, "height_m": 2.50, "material": "stainless_steel"},
]

# Concrete density
_CONCRETE_DENSITY_KG_M3: float = 2400.0
_STEEL_DENSITY_KG_M3: float = 7850.0


class WaterTank:
    """Water storage tank sizing and structural considerations.

    การออกแบบถังเก็บน้ำ — ขนาด, โครงสร้าง, ท่อเข้า-ออก-ล้น,
    และระดับลูกลอยสำหรับปั๊มน้ำอัตโนมัติ.

    Covers:
        - Required volume per persons + garden + fire reserve
        - Tank dimension estimation (cylindrical / rectangular)
        - Structural load on supporting slab
        - Float switch ON/OFF/alarm levels
        - Inlet / outlet / overflow pipe sizing

    Typical usage::

        wt = WaterTank()
        vol = wt.required_volume(persons=4, garden_area_m2=50, fire_reserve=True)
        dim = wt.tank_dimensions(vol["total_volume"])
        struct = wt.structural_load(vol["total_volume"])
        levels = wt.float_switch_levels(dim["height_m"])
    """

    STORAGE_PER_PERSON_L: int = 200
    """Storage per person per day (litres) — Thai residential standard."""

    FIRE_RESERVE_L: int = 2000
    """Minimum fire reserve for residential (litres)."""

    GARDEN_RATE_L_M2: float = 5.0
    """Garden irrigation allowance (L/m²/day)."""

    # ──────────────────────────────────────────────────────────────────────────
    #  Construction
    # ──────────────────────────────────────────────────────────────────────────

    def __init__(self, concrete_f_c: float = 24.0, steel_fy: float = 400.0) -> None:
        """Initialise with material properties.

        Args:
            concrete_f_c: Concrete compressive strength (MPa), default 24.0
            steel_fy: Steel yield strength (MPa), default 400.0

        Raises:
            ValueError: If *concrete_f_c* ≤ 0 or *steel_fy* ≤ 0
        """
        if concrete_f_c <= 0:
            raise ValueError(f"concrete_f_c must be > 0, got {concrete_f_c}")
        if steel_fy <= 0:
            raise ValueError(f"steel_fy must be > 0, got {steel_fy}")

        self.concrete_f_c: float = concrete_f_c
        self.steel_fy: float = steel_fy

        logger.debug("WaterTank initialised: f_c=%.1f MPa, fy=%.1f MPa", concrete_f_c, steel_fy)

    # ──────────────────────────────────────────────────────────────────────────
    #  Public API
    # ──────────────────────────────────────────────────────────────────────────

    def required_volume(
        self,
        persons: int,
        days_storage: float = 1.0,
        garden_area_m2: float = 0.0,
        fire_reserve: bool = False,
    ) -> Dict:
        """Calculate total required water storage volume.

        คำนวณปริมาตรถังเก็บน้ำที่ต้องการ

        ``V = persons × 200L × days + garden × 5L/m² + fire_reserve``
        (หาก fire_reserve เป็น True จะบวกเพิ่ม 2000 L)

        Args:
            persons: Number of occupants / จำนวนผู้อยู่อาศัย
            days_storage: Days of storage capacity (default 1.0)
            garden_area_m2: Garden / planting area in m² (default 0)
            fire_reserve: Include 2000 L fire reserve (default False)
                          รวมถังสำรองดับเพลิง 2000 L

        Returns:
            Dict with keys::

                - persons (int)
                - days_storage (float)
                - daily_volume (float): Volume needed per day (L)
                - garden_volume (float): Garden irrigation allowance (L)
                - fire_reserve_volume (float): Fire reserve included (L)
                - total_volume (float): Total required volume (L)
                - tank_count (int): Number of standard tanks required
                - recommended_tank (str): Recommended commercial tank size
                - min_requirement_note (str): Code minimum note
        """
        if persons < 1:
            raise ValueError("persons ต้องมีค่าอย่างน้อย 1 (must be ≥ 1)")
        if days_storage <= 0:
            raise ValueError("days_storage ต้องมากกว่า 0")
        if garden_area_m2 < 0:
            raise ValueError("garden_area_m2 ต้องไม่ติดลบ")

        daily_volume = float(persons) * self.STORAGE_PER_PERSON_L
        garden_volume = garden_area_m2 * self.GARDEN_RATE_L_M2
        fire_reserve_volume = float(self.FIRE_RESERVE_L) if fire_reserve else 0.0

        total_volume = daily_volume * days_storage + garden_volume + fire_reserve_volume

        # Apply minimum per Thai Building Code
        min_note = ""
        if total_volume < 1000:
            min_note = "ปริมาตรต่ำกว่าขนาดต่ำสุดของ มอก. — แนะนำอย่างน้อย 1,000 L"

        # Recommend nearest standard tank
        recommended = _recommend_tank(total_volume)
        tank_count = recommended["count"]

        return {
            "persons": persons,
            "days_storage": days_storage,
            "daily_volume": round(daily_volume, 1),
            "garden_volume": round(garden_volume, 1),
            "fire_reserve_volume": fire_reserve_volume,
            "total_volume": round(total_volume, 1),
            "tank_count": tank_count,
            "recommended_tank": recommended["description"],
            "min_requirement_note": min_note if min_note else "OK",
        }

    def tank_dimensions(
        self,
        volume_L: float,
        tank_type: str = "cylindrical_vertical",
    ) -> Dict:
        """Calculate tank dimensions based on volume and type.

        คำนวณขนาดถังเก็บน้ำตามปริมาตรและประเภท

        Cylindrical vertical: ``V = π × D² × H / 4``
            Typical H = 1.5-2.5 m, D = 0.8-2.0 m for residential.

        Rectangular: ``V = L × W × H``  (L:W = 2:1 assumed)

        Args:
            volume_L: Required volume in litres
            tank_type: ``'cylindrical_vertical'`` or ``'rectangular'``
                       (default ``'cylindrical_vertical'``)

        Returns:
            Dict with keys::

                - volume_L (float)
                - volume_m3 (float)
                - tank_type (str)
                - diameter_m (float or None): Cylinder diameter (m)
                - length_m (float or None): Rectangle length (m)
                - width_m (float or None): Rectangle width (m)
                - height_m (float): Tank height (m)
                - footprint_m2 (float): Ground area occupied (m²)
        """
        if volume_L <= 0:
            raise ValueError("volume_L ต้องมากกว่า 0")
        if tank_type not in ("cylindrical_vertical", "rectangular"):
            raise ValueError(f"tank_type must be 'cylindrical_vertical' or 'rectangular', got '{tank_type}'")

        volume_m3 = volume_L / 1000.0

        if tank_type == "cylindrical_vertical":
            # Assume aspect ratio H:D ≈ 1.5:1 for optimal shape
            # V = π × D² × H / 4  with H = 1.5 × D
            # → V = π × D² × 1.5D / 4 = 1.1781 × D³
            d_m = (volume_m3 / 1.1781) ** (1.0 / 3.0)
            # Clamp to reasonable ranges
            d_m = max(0.60, min(2.50, d_m))
            h_m = 1.5 * d_m
            # Re-compute to ensure volume is met
            actual_vol_m3 = math.pi * d_m ** 2 * h_m / 4.0
            if actual_vol_m3 < volume_m3:
                h_m = volume_m3 / (math.pi * d_m ** 2 / 4.0)
            footprint_m2 = math.pi * (d_m / 2.0) ** 2

            return {
                "volume_L": round(volume_L, 1),
                "volume_m3": round(volume_m3, 3),
                "tank_type": tank_type,
                "diameter_m": round(d_m, 2),
                "length_m": None,
                "width_m": None,
                "height_m": round(h_m, 2),
                "footprint_m2": round(footprint_m2, 2),
            }
        else:
            # Rectangular — L:W = 2:1, liquid depth ~1.5 m
            lw_ratio = 2.0
            depth_m = 1.5
            area_m2 = volume_m3 / depth_m
            w_m = math.sqrt(area_m2 / lw_ratio)
            l_m = lw_ratio * w_m
            h_m = depth_m + 0.3  # freeboard

            return {
                "volume_L": round(volume_L, 1),
                "volume_m3": round(volume_m3, 3),
                "tank_type": tank_type,
                "diameter_m": None,
                "length_m": round(l_m, 2),
                "width_m": round(w_m, 2),
                "height_m": round(h_m, 2),
                "footprint_m2": round(l_m * w_m, 2),
            }

    def structural_load(
        self,
        tank_volume_L: float,
        tank_material: str = "stainless_steel",
    ) -> Dict:
        """Calculate load on supporting structure.

        คำนวณน้ำหนักบรรทุกบนโครงสร้างรองรับ

        Water: 1000 kg/m³.
        Tank self-weight: +15-20 % of water weight.

        Args:
            tank_volume_L: Tank volume in litres
            tank_material: Tank material / วัสดุถัง:
                ``'stainless_steel'`` (+15 %), ``'steel'`` (+20 %),
                ``'concrete'`` (+50 %), ``'polyethylene'`` (+10 %)

        Returns:
            Dict with keys::

                - water_volume_m3 (float)
                - water_weight_kg (float)
                - tank_weight_kg (float)
                - total_weight_kg (float)
                - load_kN (float): Total load in kilonewtons
                - footprint_m2 (float): Derived tank base area (m²)
                - pressure_kPa (float): Bearing pressure on slab (kPa)
                - recommendation (str): Structural note if pressure > 20 kPa
        """
        if tank_volume_L <= 0:
            raise ValueError("tank_volume_L ต้องมากกว่า 0")

        # Additional weight factor per material
        weight_factors = {
            "stainless_steel": 0.15,
            "steel": 0.20,
            "concrete": 0.50,
            "polyethylene": 0.10,
        }
        factor = weight_factors.get(tank_material, 0.15)

        water_vol_m3 = tank_volume_L / 1000.0
        water_weight_kg = water_vol_m3 * 1000.0
        tank_weight_kg = water_weight_kg * factor
        total_weight_kg = water_weight_kg + tank_weight_kg
        load_kN = total_weight_kg * 9.81 / 1000.0

        # Estimate footprint from tank volume (assume cylindrical, H≈1.5×D)
        d_est = (tank_volume_L / 1000.0 / 1.1781) ** (1.0 / 3.0)
        d_est = max(0.60, min(2.50, d_est))
        footprint_m2 = math.pi * (d_est / 2.0) ** 2

        pressure_kPa = load_kN / footprint_m2 if footprint_m2 > 0 else 0.0

        recommendation = (
            "OK — bearing pressure within typical slab capacity (≥ 20 kPa)"
            if pressure_kPa <= 20.0
            else (
                f"High bearing pressure ({pressure_kPa:.1f} kPa) — "
                "consider reinforcing slab or distributing load with a base frame"
            )
        )

        return {
            "water_volume_m3": round(water_vol_m3, 3),
            "water_weight_kg": round(water_weight_kg, 1),
            "tank_weight_kg": round(tank_weight_kg, 1),
            "total_weight_kg": round(total_weight_kg, 1),
            "load_kN": round(load_kN, 2),
            "footprint_m2": round(footprint_m2, 2),
            "pressure_kPa": round(pressure_kPa, 2),
            "recommendation": recommendation,
        }

    def float_switch_levels(self, tank_height_m: float) -> Dict:
        """Calculate float switch activation levels.

        คำนวณระดับการทำงานของลูกลอยในถังเก็บน้ำ

        - Pump OFF / Tank Full:      90 % height
        - Pump ON  / Tank Refill:    25 % height (hysteresis ~65 %)
        - Alarm Low:                 10 % height
        - Alarm High:                95 % height

        Args:
            tank_height_m: Total tank height (m)

        Returns:
            Dict with keys::

                - tank_height_m (float)
                - pump_off_level_m (float): Pump OFF at 90 %
                - pump_on_level_m (float):  Pump ON at 25 %
                - alarm_low_level_m (float):  Low-level alarm at 10 %
                - alarm_high_level_m (float): High-level alarm at 95 %
                - hysteresis_m (float): Difference between ON and OFF (m)
                - usable_range_m (float): Pump ON to Pump OFF range (m)
                - dead_volume_L_per_m (float): Approx volume per metre height
        """
        if tank_height_m <= 0:
            raise ValueError("tank_height_m ต้องมากกว่า 0")

        pump_off = 0.90 * tank_height_m
        pump_on = 0.25 * tank_height_m
        alarm_low = 0.10 * tank_height_m
        alarm_high = 0.95 * tank_height_m
        hysteresis_m = pump_off - pump_on
        usable_range_m = pump_off - pump_on

        # Approximate volume per metre (if we know footprint from a cylinder)
        # Estimate footprint from height using typical H:D=1.5:1
        d_est = tank_height_m / 1.5
        base_area_m2 = math.pi * (d_est / 2.0) ** 2
        dead_vol_per_m = base_area_m2 * 1000.0  # L/m

        return {
            "tank_height_m": tank_height_m,
            "pump_off_level_m": round(pump_off, 3),
            "pump_on_level_m": round(pump_on, 3),
            "alarm_low_level_m": round(alarm_low, 3),
            "alarm_high_level_m": round(alarm_high, 3),
            "hysteresis_m": round(hysteresis_m, 3),
            "usable_range_m": round(usable_range_m, 3),
            "dead_volume_L_per_m": round(dead_vol_per_m, 1),
        }

    def inlet_pipe_size(self, fill_rate_L_min: float = 20.0) -> Dict:
        """Size inlet pipe based on fill rate.

        ขนาดท่อน้ำเข้าตามอัตราการเติมน้ำ

        Uses velocity ≤ 2.4 m/s (UPC max) to compute minimum internal diameter::

            d_min_mm = √(4 × Q / (π × V_max)) × 1000

        Typical residential fill: 20 L/min → ½" – ¾" PVC.

        Args:
            fill_rate_L_min: Fill rate in litres per minute (default 20.0)

        Returns:
            Dict with keys::

                - fill_rate_L_min (float)
                - fill_rate_L_s (float)
                - min_diameter_mm (float): Theoretical min ID (mm)
                - recommended_pipe_nominal (str): e.g. ``"½\" (15mm)"``
                - velocity_at_recommended_ms (float): Actual velocity (m/s)
                - velocity_status (str): Within / exceeds UPC limits
        """
        if fill_rate_L_min <= 0:
            raise ValueError("fill_rate_L_min ต้องมากกว่า 0")

        Q_L_s = fill_rate_L_min / 60.0
        Q_m3s = Q_L_s / 1000.0
        v_max = 2.4  # m/s (UPC)

        d_min_m = math.sqrt(4.0 * Q_m3s / (math.pi * v_max))
        d_min_mm = d_min_m * 1000.0

        # Map to nearest nominal PVC size (ID, Class 5 from มอก. 17)
        pvc_sizes: List[Tuple[str, float]] = [
            ("½\" (15mm)", 18.0),
            ("¾\" (20mm)", 22.8),
            ("1\" (25mm)", 29.0),
            ("1½\" (40mm)", 42.6),
            ("2\" (50mm)", 53.6),
        ]

        recommended = pvc_sizes[-1]
        for name, id_mm in pvc_sizes:
            if id_mm >= d_min_mm:
                recommended = (name, id_mm)
                break

        rec_name, rec_id = recommended
        rec_id_m = rec_id / 1000.0
        A = math.pi * rec_id_m ** 2 / 4.0
        actual_v = Q_m3s / A if A > 0 else 0.0

        if actual_v > 2.4:
            v_status = "เกินค่าสูงสุด UPC (Exceeds UPC max 2.4 m/s) — ใช้ท่อขนาดใหญ่ขึ้น"
        elif actual_v > 1.8:
            v_status = "สูงแต่ยอมรับได้ (High but acceptable)"
        elif actual_v >= 1.2:
            v_status = "อยู่ในเกณฑ์เหมาะสม (Optimal range 1.2-1.8 m/s)"
        else:
            v_status = "ต่ำกว่าเกณฑ์ (Below optimal)"

        return {
            "fill_rate_L_min": fill_rate_L_min,
            "fill_rate_L_s": round(Q_L_s, 4),
            "min_diameter_mm": round(d_min_mm, 2),
            "recommended_pipe_nominal": rec_name,
            "velocity_at_recommended_ms": round(actual_v, 3),
            "velocity_status": v_status,
        }

    def overflow_size(self, inlet_diameter_mm: float) -> float:
        """Calculate minimum overflow pipe diameter.

        ขนาดท่อล้น — 2 × inlet diameter (standard plumbing practice).
        Minimum 50 mm (2") for residential.

        Args:
            inlet_diameter_mm: Inlet pipe inside diameter (mm)

        Returns:
            Minimum overflow diameter in mm, rounded to standard PVC size
        """
        if inlet_diameter_mm <= 0:
            raise ValueError("inlet_diameter_mm ต้องมากกว่า 0")

        raw_size = max(50.0, 2.0 * inlet_diameter_mm)

        # Round to nearest standard nominal size
        standard_sizes = [50.0, 53.6, 80.0, 103.2, 114.3]
        for s in standard_sizes:
            if s >= raw_size:
                return s
        return standard_sizes[-1]


# ──────────────────────────────────────────────────────────────────────────────
#  Internal helper
# ──────────────────────────────────────────────────────────────────────────────


def _recommend_tank(volume_L: float) -> Dict:
    """Find the closest standard tank size from the Thai market list.

    Args:
        volume_L: Required volume in litres

    Returns:
        Dict with ``count`` (number of tanks) and ``description``
    """
    if volume_L <= 0:
        return {"count": 0, "description": "No volume specified"}

    # Find the smallest tank that covers the volume, or cascade multiples
    for tank in _STANDARD_TANKS:
        if tank["volume_L"] >= volume_L:
            return {
                "count": 1,
                "description": f"{tank['volume_L']} L {tank['material']} (ø{tank['diameter_m']}m × H{tank['height_m']}m)",
            }

    # Volume exceeds largest standard — use multiple largest tanks
    largest = _STANDARD_TANKS[-1]
    count = math.ceil(volume_L / largest["volume_L"])
    return {
        "count": count,
        "description": f"{count} × {largest['volume_L']} L {largest['material']} (ø{largest['diameter_m']}m × H{largest['height_m']}m)",
    }
