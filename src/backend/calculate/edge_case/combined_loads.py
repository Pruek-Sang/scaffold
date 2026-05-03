"""
Combined Load Analysis — รวมการคำนวณโหลดทั้งไฟฟ้า โครงสร้าง และประปา
Real BIM scenario: Total building load on foundation, column load from MEP equipment

References:
    ASCE 7-22 Chapter 2 — Load Combinations (LRFD & ASD)
    ACI 318-19 Chapter 10 — Columns
    วสท. 1001 — มาตรฐานน้ำหนักบรรทุก
    วสท. 1003 — มาตรฐานการออกแบบอาคารต้านทานแรงลม
    ASPE Plumbing Design Handbook — Equipment weights
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from ..civil.loads import LoadCalculator as CivilLoadCalculator
from ..civil.loads import LoadCase, LoadCombination


# ── Constants ──────────────────────────────────────────────────────────────────

_WATER_DENSITY_KG_PER_L: float = 1.0
"""1 liter of water = 1 kg."""

_TANK_SELF_WEIGHT_FACTOR: float = 0.15
"""Tank self-weight = 15% of water weight (typical for GRP/steel tank)."""

_DAF_MIN: float = 1.5
_DAF_MAX: float = 2.0
"""Dynamic amplification factor range for rotating equipment on slab."""

_DAF_SLAB_ON_GROUND: float = 1.25
"""Dynamic amplification factor for slab-on-grade pump support."""

_GRAVITY_MS2: float = 9.81
"""Standard gravity in m/s²."""


class CombinedLoadAnalyzer:
    """Analyze combined loads from all building systems on structure.

    เครื่องมือวิเคราะห์น้ำหนักบรรทุกผสมจากระบบต่างๆ ของอาคารที่มีผลต่อโครงสร้าง
    รวมโหลดจากระบบไฟฟ้า ระบบประปา และน้ำหนักโครงสร้าง
    """

    # ──────────────────────────────────────────────────────────────────────────
    #  Equipment Dead Load
    # ──────────────────────────────────────────────────────────────────────────

    def equipment_dead_load(self, equipment_list: List[Dict[str, Any]]) -> Dict:
        """Calculate total dead load from MEP equipment on roof/slab.

        คำนวณน้ำหนักบรรทุกคงที่รวมจากอุปกรณ์ระบบประกอบอาคารบนหลังคาหรือพื้น

        Equipment list format:
            [
                {
                    'name': str,
                    'weight_kg': float,
                    'area_occupied_m2': float
                },
                ...
            ]

        Includes: water tanks, pumps, AC condensers, electrical panels, solar panels.

        Args:
            equipment_list: List of equipment items with name, weight_kg, area_occupied_m2 /
                            รายการอุปกรณ์ {ชื่อ, น้ำหนักกก., พื้นที่ตร.ม.}

        Returns:
            Dict with keys:
                - total_weight_kg (float): Sum of all equipment weights (kg)
                - total_weight_kN (float): Total weight converted to kN
                - total_area_m2 (float): Sum of occupied areas (m²)
                - average_pressure_kPa (float): Weight / area (kPa)
                - equipment_count (int): Number of items
                - breakdown (list): Per-item details
                - warning (str): Warning if pressure exceeds typical slab capacity (~5 kPa)
        """
        if not equipment_list:
            return {
                "total_weight_kg": 0.0,
                "total_weight_kN": 0.0,
                "total_area_m2": 0.0,
                "average_pressure_kPa": 0.0,
                "equipment_count": 0,
                "breakdown": [],
                "warning": "No equipment provided. / ไม่มีข้อมูลอุปกรณ์",
            }

        total_weight_kg = 0.0
        total_area_m2 = 0.0
        breakdown: List[Dict[str, Any]] = []

        for eq in equipment_list:
            name = eq.get("name", "Unnamed")
            weight_kg = float(eq.get("weight_kg", 0.0))
            area_m2 = float(eq.get("area_occupied_m2", 0.0))

            total_weight_kg += weight_kg
            total_area_m2 += area_m2

            # Per-equipment pressure on slab
            pressure_kPa = (weight_kg * _GRAVITY_MS2 / 1000.0) / area_m2 if area_m2 > 0 else 0.0

            breakdown.append({
                "name": name,
                "weight_kg": round(weight_kg, 2),
                "weight_kN": round(weight_kg * _GRAVITY_MS2 / 1000.0, 4),
                "area_occupied_m2": round(area_m2, 4),
                "pressure_kPa": round(pressure_kPa, 3),
            })

        total_weight_kN = total_weight_kg * _GRAVITY_MS2 / 1000.0
        average_pressure_kPa = (
            (total_weight_kN / total_area_m2) if total_area_m2 > 0 else 0.0
        )

        # Warning: typical reinforced concrete slab can take ~5-7 kPa point load,
        # higher if spread. If average pressure exceeds 5 kPa, flag it.
        warnings: List[str] = []
        if average_pressure_kPa > 5.0:
            warnings.append(
                f"Average equipment pressure ({average_pressure_kPa:.2f} kPa) exceeds "
                f"5 kPa typical slab capacity. Consider steel spreader plates. / "
                f"แรงดันเฉลี่ยเกิน 5 kPa ซึ่งเป็นค่าปกติที่พื้นรับได้ ควรใช้แผ่นกระจายน้ำหนัก"
            )

        return {
            "total_weight_kg": round(total_weight_kg, 2),
            "total_weight_kN": round(total_weight_kN, 4),
            "total_area_m2": round(total_area_m2, 4),
            "average_pressure_kPa": round(average_pressure_kPa, 3),
            "equipment_count": len(equipment_list),
            "breakdown": breakdown,
            "warning": " | ".join(warnings) if warnings else "",
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Water Tank Structural Impact
    # ──────────────────────────────────────────────────────────────────────────

    def water_tank_structural_impact(
        self,
        tank_volume_L: float,
        slab_thickness_mm: float,
        slab_f_c: float = 24.0,
        slab_reinforcement_ratio: float = 0.005,
    ) -> Dict:
        """Check if roof slab can support water tank weight at full capacity.

        ตรวจสอบว่าพื้นดาดฟ้ารับน้ำหนักถังน้ำที่เต็มความจุได้หรือไม่

        1L water = 1kg. Tank dead load includes tank itself (+15% of water weight).
        Uses slab moment capacity check per ACI 318 simplified approach.

        Args:
            tank_volume_L: Tank capacity in liters / ความจุถัง (ลิตร)
            slab_thickness_mm: Roof slab thickness (mm) / ความหนาพื้นดาดฟ้า (มม.)
            slab_f_c: Concrete compressive strength (MPa), default 24 MPa /
                      กำลังอัดคอนกรีต (MPa)
            slab_reinforcement_ratio: ρ = As/(b×d), default 0.005 (typical) /
                                      อัตราส่วนเหล็กเสริม

        Returns:
            Dict with keys:
                - water_weight_kg (float): Weight of water at full capacity (kg)
                - tank_self_weight_kg (float): Tank self-weight (kg)
                - total_weight_kg (float): Total weight on slab (kg)
                - total_weight_kN (float): Total in kN
                - pressure_on_slab_kPa (float): Pressure assuming 1m² footprint
                - slab_moment_capacity (dict): Simplified moment capacity check
                - is_adequate (bool): Whether slab can support the load
                - warning (str): Thai + English warning
        """
        water_weight_kg = tank_volume_L * _WATER_DENSITY_KG_PER_L
        tank_self_weight_kg = water_weight_kg * _TANK_SELF_WEIGHT_FACTOR
        total_weight_kg = water_weight_kg + tank_self_weight_kg
        total_weight_kN = total_weight_kg * _GRAVITY_MS2 / 1000.0

        # Assume tank footprint ~1 m² for initial check (adjustable by user)
        # Typical small roof tank: 1m² base area per 1000L
        assumed_footprint_m2 = max(tank_volume_L / 1000.0, 0.5)
        pressure_on_slab_kPa = total_weight_kN / assumed_footprint_m2

        # Slab capacity check (simplified ACI 318 flexure)
        d_mm = slab_thickness_mm - 25.0  # Assume 25 mm cover
        b_mm = 1000.0  # 1 m strip
        As_mm2 = slab_reinforcement_ratio * b_mm * d_mm

        # Moment due to point load: M ≈ P × L / 4 for simple span (worst case)
        # Assume tributary width 1m, span ~3m
        assumed_span_m = 3.0
        moment_kN_m = total_weight_kN * assumed_span_m / 4.0  # Simply supported

        # Nominal moment capacity (simplified)
        a_mm = As_mm2 * 400.0 / (0.85 * slab_f_c * b_mm)  # fy=400 MPa
        phi_Mn_Nmm = 0.9 * As_mm2 * 400.0 * (d_mm - a_mm / 2.0)
        phi_Mn_kNm = phi_Mn_Nmm / 1e6

        is_adequate = phi_Mn_kNm >= moment_kN_m

        warnings: List[str] = []
        if not is_adequate:
            warnings.append(
                f"Slab may NOT support tank at full capacity. "
                f"Applied moment {moment_kN_m:.2f} kN·m > capacity {phi_Mn_kNm:.2f} kN·m. "
                f"Increase slab thickness or add stronger reinforcement. / "
                f"พื้นอาจรับน้ำหนักถังน้ำเต็มที่ไม่ได้ โมเมนต์เกินกำลัง"
            )

        slab_check = {
            "slab_thickness_mm": slab_thickness_mm,
            "effective_depth_mm": round(d_mm, 1),
            "assumed_footprint_m2": round(assumed_footprint_m2, 2),
            "reinforcement_ratio": slab_reinforcement_ratio,
            "moment_applied_kNm": round(moment_kN_m, 3),
            "moment_capacity_kNm": round(phi_Mn_kNm, 3),
            "is_adequate": is_adequate,
        }

        return {
            "water_weight_kg": round(water_weight_kg, 1),
            "tank_self_weight_kg": round(tank_self_weight_kg, 1),
            "total_weight_kg": round(total_weight_kg, 1),
            "total_weight_kN": round(total_weight_kN, 3),
            "assumed_footprint_m2": round(assumed_footprint_m2, 2),
            "pressure_on_slab_kPa": round(pressure_on_slab_kPa, 3),
            "slab_moment_capacity": slab_check,
            "is_adequate": is_adequate,
            "warning": " | ".join(warnings) if warnings else "",
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Pump Vibration Effect
    # ──────────────────────────────────────────────────────────────────────────

    def pump_vibration_effect(
        self,
        pump_power_kW: float,
        pump_weight_kg: float,
        support_type: str = "slab",
    ) -> Dict:
        """Calculate dynamic amplification factor for pump vibration.

        คำนวณปัจจัยขยายพลศาสตร์ (DAF) สำหรับแรงสั่นสะเทือนของปั๊ม

        DAF = 1.5-2.0 for rotating equipment on slab. Add 25% to static load.
        For slab-on-grade, use DAF = 1.25 (less amplification).

        Per ASPE and ACI guidelines:
            - Rotating equipment on elevated slab: DAF = 1.5-2.0
            - Slab-on-grade: DAF ≈ 1.25
            - With vibration isolation: DAF can be reduced by 30-50%

        Args:
            pump_power_kW: Pump motor power in kW / กำลังปั๊ม (กิโลวัตต์)
            pump_weight_kg: Pump weight in kg / น้ำหนักปั๊ม (กก.)
            support_type: 'slab' (elevated) or 'slab_on_grade' or 'isolated' /
                          ประเภทฐานรองรับ

        Returns:
            Dict with keys:
                - static_load_kN (float): Pump weight as static load (kN)
                - daf (float): Dynamic amplification factor used
                - dynamic_load_kN (float): DAF × static load (kN)
                - equivalent_added_load_kN (float): Extra load due to vibration (kN)
                - recommended_isolation (str): Vibration isolation recommendation
                - warning (str): If dynamic load is significant relative to static
        """
        static_load_N = pump_weight_kg * _GRAVITY_MS2
        static_load_kN = static_load_N / 1000.0

        # Determine DAF based on support type
        support_type_norm = support_type.lower().replace(" ", "_")
        if support_type_norm == "slab_on_grade":
            daf = _DAF_SLAB_ON_GROUND
            daf_note = (
                "Slab-on-grade: lower amplification (DAF=1.25). / "
                "พื้นบนดิน: การขยายตัวต่ำ"
            )
        elif support_type_norm == "isolated":
            daf = _DAF_MIN  # With isolation, use lower bound
            daf_note = (
                "With vibration isolation: DAF=1.5 (lower bound). / "
                "มีแผ่นกันสะเทือน: DAF=1.5"
            )
        else:  # 'slab' or elevated
            # Determine DAF within range based on pump power
            # More powerful pumps get higher DAF
            if pump_power_kW <= 1.0:
                daf = _DAF_MIN
            elif pump_power_kW >= 10.0:
                daf = _DAF_MAX
            else:
                daf = _DAF_MIN + (_DAF_MAX - _DAF_MIN) * (pump_power_kW - 1.0) / 9.0
            daf_note = (
                f"Elevated slab: DAF={daf:.2f} (interpolated by power). / "
                f"พื้นยกสูง: DAF ตามกำลังปั๊ม"
            )

        dynamic_load_kN = daf * static_load_kN
        equivalent_added_load_kN = dynamic_load_kN - static_load_kN

        # Recommendation
        if pump_power_kW > 5.0:
            recommended_isolation = (
                f"RECOMMENDED: Spring vibration isolators or inertia base. "
                f"Pump >5 kW needs structural slab stiffening. / "
                f"แนะนำ: แผ่นกันสะเทือนแบบสปริงหรือฐานเฉื่อย "
                f"ปั๊ม >5kW ต้องเสริมพื้น"
            )
        elif pump_power_kW > 1.5:
            recommended_isolation = (
                f"RECOMMENDED: Neoprene/rubber vibration pads. / "
                f"แนะนำ: แผ่นยางกันสะเทือน"
            )
        else:
            recommended_isolation = (
                f"Small pump — standard rubber mounts sufficient. / "
                f"ปั๊มเล็ก — ใช้ยางรองก็เพียงพอ"
            )

        # Warning if dynamic load is significant
        warning = ""
        if equivalent_added_load_kN > static_load_kN * 0.5:
            warning = (
                f"Dynamic load ({dynamic_load_kN:.2f} kN) is significantly higher "
                f"than static ({static_load_kN:.2f} kN). Structural verification "
                f"recommended. / แรงพลศาสตร์สูงกว่าแรงสถิตอย่างมีนัยสำคัญ "
                f"ควรตรวจสอบโครงสร้าง"
            )

        return {
            "static_load_kN": round(static_load_kN, 3),
            "pump_power_kW": pump_power_kW,
            "pump_weight_kg": pump_weight_kg,
            "support_type": support_type,
            "daf": round(daf, 3),
            "daf_note": daf_note,
            "dynamic_load_kN": round(dynamic_load_kN, 3),
            "equivalent_added_load_kN": round(equivalent_added_load_kN, 3),
            "recommended_isolation": recommended_isolation,
            "warning": warning,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Column Total Load (Structural + MEP)
    # ──────────────────────────────────────────────────────────────────────────

    def column_total_load(
        self,
        column_tributary_area_m2: float,
        floors_above: int,
        floor_dead_load_kPa: float,
        floor_live_load_kPa: float = 2.0,
        mep_equipment_on_column_kN: float = 0.0,
    ) -> Dict:
        """Calculate total axial load on column including structural + MEP.

        คำนวณน้ำหนักบรรทุกตามแนวแกนรวมที่กระทำต่อเสา รวมน้ำหนักโครงสร้างและอุปกรณ์ MEP

        Uses civil/loads.py and ASCE 7 load combinations.

        The total load per floor:
            D_i = floor_dead_load_kPa × tributary_area
            L_i = floor_live_load_kPa × tributary_area
            MEP_i = mep_equipment_on_column_kN (distributed per floor or total)

        Dead load accumulates fully.
        Live load may be reduced per ASCE 7 Section 4.7 (live load reduction).
        MEP load treated as dead load (long-term equipment weight).

        LRFD combinations (ASCE 7-22):
            - 1.4D (governs for high dead load)
            - 1.2D + 1.6L (governs for high live load)

        Args:
            column_tributary_area_m2: Tributary area per floor (m²) /
                                      พื้นที่รับน้ำหนักต่อชั้น (ตร.ม.)
            floors_above: Number of floors above the column /
                          จำนวนชั้นที่อยู่เหนือเสา
            floor_dead_load_kPa: Dead load per unit area (kPa) /
                                 น้ำหนักบรรทุกคงที่ต่อพื้นที่ (kPa)
            floor_live_load_kPa: Live load per unit area (kPa), default 2.0 /
                                 น้ำหนักบรรทุกจรต่อพื้นที่ (kPa)
            mep_equipment_on_column_kN: Additional MEP equipment load on column (kN) /
                                        น้ำหนักอุปกรณ์ MEP เพิ่มเติมบนเสา (kN)

        Returns:
            Dict with keys:
                - total_dead_load_kN (float): Accumulated dead load from all floors
                - total_live_load_kN (float): Accumulated live load (reduced)
                - total_mep_load_kN (float): MEP equipment load on column
                - total_service_load_kN (float): D + L + MEP (unfactored)
                - lrfd_combinations (list): Factored loads per ASCE 7 LRFD
                - max_factored_load_kN (float): Governing factored axial load
                - governing_combo (str): Which LRFD combo governs
                - warning (str): If load is high for typical column
        """
        if column_tributary_area_m2 <= 0:
            raise ValueError(
                f"column_tributary_area_m2 must be > 0, got {column_tributary_area_m2}. / "
                f"พื้นที่รับน้ำหนักต้องมากกว่า 0"
            )
        if floors_above < 0:
            raise ValueError(
                f"floors_above must be ≥ 0, got {floors_above}. / "
                f"จำนวนชั้นต้องไม่ติดลบ"
            )

        # Accumulate loads
        total_D_kN = floor_dead_load_kPa * column_tributary_area_m2 * floors_above
        total_L_kN = floor_live_load_kPa * column_tributary_area_m2 * floors_above
        total_MEP_kN = mep_equipment_on_column_kN

        # Live load reduction per ASCE 7 Section 4.7
        # Only apply if tributary area > 40 m² (typical column for interior)
        if column_tributary_area_m2 * floors_above > 40.0:
            # Simplified: use Kll=4.0 (interior column)
            Kll = 4.0
            A_t = column_tributary_area_m2 * floors_above
            sqrt_term = math.sqrt(Kll * A_t)
            reduction_factor = max(0.25 + 4.57 / sqrt_term, 0.4)  # ≥ 0.4 for 2+ floors
            reduction_factor = min(reduction_factor, 1.0)
            reduced_L = total_L_kN * reduction_factor
            live_reduction_note = (
                f"Live load reduced by factor {reduction_factor:.3f} "
                f"(Kll×At={Kll}×{A_t:.0f}={Kll*A_t:.0f}). / "
                f"ลดน้ำหนักจรเหลือ {reduction_factor:.1%}"
            )
        else:
            reduced_L = total_L_kN
            reduction_factor = 1.0
            live_reduction_note = (
                "No live load reduction (tributary area ≤ 40 m²). / "
                "ไม่มีการลดน้ำหนักจร"
            )

        total_service_load_kN = total_D_kN + reduced_L + total_MEP_kN

        # LRFD combinations
        lc = LoadCase(D=total_D_kN / column_tributary_area_m2 / max(floors_above, 1),
                      L=reduced_L / column_tributary_area_m2 / max(floors_above, 1))
        combos = LoadCombination.lrfd_combinations(lc)

        # Convert combo values back to total kN
        factored_combos: List[Dict[str, Any]] = []
        for c in combos:
            factored = c["value"] * column_tributary_area_m2 * max(floors_above, 1)
            factored_combos.append({
                "combo_id": c["combo_id"],
                "formula": c["formula"],
                "value_kN": round(factored, 3),
                "summary": c["summary"],
            })

        # Find governing combination
        max_entry = max(factored_combos, key=lambda x: x["value_kN"])

        # Warning for high load
        # Typical 300×300 mm column capacity ≈ 1500-2000 kN (f'c=24 MPa, 2% steel)
        warning = ""
        if max_entry["value_kN"] > 1800.0:
            warning = (
                f"Factored load ({max_entry['value_kN']:.0f} kN) is high. "
                f"Typical 300×300mm column (f'c=24 MPa) supports ~1800 kN. "
                f"Consider larger column section or higher f'c. / "
                f"น้ำหนักบรรทุกสูง อาจต้องใช้เสาขนาดใหญ่ขึ้น"
            )

        return {
            "total_dead_load_kN": round(total_D_kN, 3),
            "total_live_load_kN": round(total_L_kN, 3),
            "reduced_live_load_kN": round(reduced_L, 3),
            "live_load_reduction_factor": round(reduction_factor, 4),
            "live_reduction_note": live_reduction_note,
            "total_mep_load_kN": round(total_MEP_kN, 3),
            "total_service_load_kN": round(total_service_load_kN, 3),
            "lrfd_combinations": factored_combos,
            "max_factored_load_kN": max_entry["value_kN"],
            "governing_combo": f"Combo {max_entry['combo_id']}: {max_entry['formula']}",
            "parameters": {
                "tributary_area_m2": column_tributary_area_m2,
                "floors_above": floors_above,
                "dead_load_kPa": floor_dead_load_kPa,
                "live_load_kPa": floor_live_load_kPa,
                "mep_equipment_kN": mep_equipment_on_column_kN,
            },
            "warning": warning,
        }
