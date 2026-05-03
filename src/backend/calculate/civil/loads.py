"""Load Calculation and Load Combination per ASCE 7-22 and วสท. 1001/1003.

การคำนวณน้ำหนักบรรทุกและการรวมแรงตามมาตรฐาน ASCE 7-22 และ วสท.

References:
    ASCE 7-22 Chapter 2 — Load Combinations (LRFD & ASD)
    ASCE 7-22 Chapter 27 — Wind Loads
    วสท. 1001 — มาตรฐานการออกแบบอาคารต้านทานแรงลม
    วสท. 1003 — มาตรฐานน้ำหนักบรรทุก
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List


# ──────────────────────────────────────────────────────────────────────────────
#  Data Models
# ──────────────────────────────────────────────────────────────────────────────


@dataclass
class LoadCase:
    """Load case definition for all load types per ASCE 7.

    นิยามค่าน้ำหนักบรรทุกแต่ละประเภท

    All values in kN/m² (kPa) unless otherwise noted.
    """

    D: float = 0.0
    """Dead load / น้ำหนักบรรทุกคงที่ (kN/m²)"""

    L: float = 0.0
    """Live load / น้ำหนักบรรทุกจร (kN/m²)"""

    Lr: float = 0.0
    """Roof live load / น้ำหนักบรรทุกจรหลังคา (kN/m²)"""

    W: float = 0.0
    """Wind load / แรงลม (kN/m²)"""

    E: float = 0.0
    """Earthquake load / แรงแผ่นดินไหว (kN/m²)"""

    S: float = 0.0
    """Snow load / น้ำหนักหิมะ (kN/m²) — typically 0 for Thailand"""

    R: float = 0.0
    """Rain load / น้ำหนักฝน (kN/m²)"""


# ──────────────────────────────────────────────────────────────────────────────
#  Load Combinations (ASCE 7-22 LRFD)
# ──────────────────────────────────────────────────────────────────────────────


class LoadCombination:
    """ASCE 7-22 LRFD Load Combinations.

    การรวมแรงสำหรับวิธีกำลัง (LRFD) ตาม ASCE 7-22

    Standard combinations (Section 2.3.2):
        1.  1.4D
        2.  1.2D + 1.6L + 0.5(Lr or S or R)
        3.  1.2D + 1.6(Lr or S or R) + (L or 0.5W)
        4.  1.2D + 1.0W + L + 0.5(Lr or S or R)
        5.  0.9D + 1.0W
        6.  1.2D + 1.0E + L + 0.2S
        7.  0.9D + 1.0E
    """

    @staticmethod
    def lrfd_combinations(lc: LoadCase) -> List[Dict[str, object]]:
        """Compute all 7 LRFD load combinations per ASCE 7-22.

        คำนวณทั้ง 7 กรณีการรวมแรงแบบ LRFD

        Args:
            lc: Load case with all load components / ค่าน้ำหนักบรรทุกทุกประเภท

        Returns:
            List of dictionaries, each containing:
                - combo_id:  Combination number / หมายเลขกรณี
                - formula:   Formula expression / สูตร
                - value:     Factored load value (kN/m²)
                - summary:   Brief description / คำอธิบาย
        """
        D = lc.D
        L = lc.L
        Lr = lc.Lr
        W = lc.W
        E = lc.E
        S = lc.S
        R = lc.R

        # LRFD combination terms per ASCE 7-22 Section 2.3.2
        combinations: List[Dict[str, object]] = [
            {
                "combo_id": 1,
                "formula": "1.4D",
                "terms": {"D": 1.4},
                "value": 1.4 * D,
                "summary": "Dead load only / น้ำหนักบรรทุกคงที่เท่านั้น",
            },
            {
                "combo_id": 2,
                "formula": "1.2D + 1.6L + 0.5(Lr or S or R)",
                "terms": {"D": 1.2, "L": 1.6, "Lr_or_S_or_R": 0.5},
                "value": 1.2 * D + 1.6 * L + 0.5 * max(Lr, S, R),
                "summary": "Live + reduced roof/snow/rain / นน.จร + นน.หลังคา/หิมะ/ฝน",
            },
            {
                "combo_id": 3,
                "formula": "1.2D + 1.6(Lr or S or R) + (L or 0.5W)",
                "terms": {"D": 1.2, "Lr_or_S_or_R": 1.6, "L_or_0.5W": 1.0},
                "value": 1.2 * D + 1.6 * max(Lr, S, R) + max(L, 0.5 * W),
                "summary": "Roof/snow/rain + live or wind / นน.หลังคา + นน.จรหรือลม",
            },
            {
                "combo_id": 4,
                "formula": "1.2D + 1.0W + L + 0.5(Lr or S or R)",
                "terms": {"D": 1.2, "W": 1.0, "L": 1.0, "Lr_or_S_or_R": 0.5},
                "value": 1.2 * D + W + L + 0.5 * max(Lr, S, R),
                "summary": "Wind + live + reduced roof / แรงลม + นน.จร + นน.หลังคา",
            },
            {
                "combo_id": 5,
                "formula": "0.9D + 1.0W",
                "terms": {"D": 0.9, "W": 1.0},
                "value": 0.9 * D + W,
                "summary": "Dead (reduced) + wind / นน.คงที่ (ลด) + แรงลม",
            },
            {
                "combo_id": 6,
                "formula": "1.2D + 1.0E + L + 0.2S",
                "terms": {"D": 1.2, "E": 1.0, "L": 1.0, "S": 0.2},
                "value": 1.2 * D + E + L + 0.2 * S,
                "summary": "Earthquake + live + part snow / แรงแผ่นดินไหว + นน.จร + หิมะ",
            },
            {
                "combo_id": 7,
                "formula": "0.9D + 1.0E",
                "terms": {"D": 0.9, "E": 1.0},
                "value": 0.9 * D + E,
                "summary": "Dead (reduced) + earthquake / นน.คงที่ (ลด) + แผ่นดินไหว",
            },
        ]

        return combinations

    @staticmethod
    def max_design_load(lc: LoadCase) -> Dict[str, object]:
        """Compute the maximum and minimum factored load from all LRFD combinations.

        คำนวณค่าน้ำหนักบรรทุกออกแบบสูงสุดและต่ำสุดจากทุกกรณี LRFD

        Args:
            lc: Load case with all load components / ค่าน้ำหนักบรรทุกทุกประเภท

        Returns:
            Dictionary with:
                - max_value:     Maximum factored load (kN/m²)
                - min_value:     Minimum factored load (kN/m²)
                - max_combo:     Combination ID producing the maximum
                - min_combo:     Combination ID producing the minimum
                - all_combos:    All 7 combination values
        """
        combos = LoadCombination.lrfd_combinations(lc)

        values = [(c["combo_id"], c["value"]) for c in combos]
        max_entry = max(values, key=lambda x: x[1])
        min_entry = min(values, key=lambda x: x[1])

        return {
            "max_value": round(max_entry[1], 4),
            "max_combo": max_entry[0],
            "min_value": round(min_entry[1], 4),
            "min_combo": min_entry[0],
            "all_combos": [
                {"combo_id": c["combo_id"], "formula": c["formula"], "value": round(c["value"], 4)}
                for c in combos
            ],
        }


# ──────────────────────────────────────────────────────────────────────────────
#  Load Calculator
# ──────────────────────────────────────────────────────────────────────────────


class LoadCalculator:
    """Calculate dead, live, wind, and other loads for typical Thai buildings.

    คำนวณน้ำหนักบรรทุกคงที่ จร และแรงลม สำหรับอาคารทั่วไปในประเทศไทย
    """

    # Materials density (kN/m³), or (kN/m²) for area-based loads
    MATERIAL_DENSITY: Dict[str, float] = {
        "concrete": 24.0,  # kN/m³ — Reinforced concrete
        "steel": 78.5,  # kN/m³ — Structural steel
        "brick_100mm": 2.5,  # kN/m² — 100 mm brick wall
        "brick_200mm": 4.5,  # kN/m² — 200 mm brick wall
        "floor_finish": 1.5,  # kN/m² — Floor finishing (tile, screed)
        "ceiling_mep": 0.75,  # kN/m² — Ceiling + MEP services
        "water_proofing": 0.5,  # kN/m² — Roof waterproofing
        "roof_tile": 0.6,  # kN/m² — Roof tiles
        "plaster": 0.4,  # kN/m² — Plastering (both sides)
    }

    # Live loads per วสท. 1001 (kN/m²)
    LIVE_LOADS: Dict[str, float] = {
        "residential_floor": 2.0,  # Residential floor
        "office": 2.5,  # Office floor
        "corridor": 3.0,  # Corridor
        "stair": 4.0,  # Stairways
        "balcony": 3.0,  # Balcony
        "parking_light": 2.5,  # Light vehicle parking
        "parking_heavy": 5.0,  # Heavy vehicle parking
        "roof_flat": 1.5,  # Flat roof (accessible)
        "roof_slope": 1.0,  # Sloped roof
        "assembly": 5.0,  # Assembly areas (hall, theater)
        "library": 3.0,  # Library stack areas
        "storage_light": 2.5,  # Light storage
        "storage_heavy": 6.0,  # Heavy storage
        "retail": 4.0,  # Retail / store
        "school_room": 2.0,  # Classroom
        "hospital_room": 2.0,  # Patient room
        "toilet": 2.0,  # Toilet areas
    }

    # ──────────────────────────────────────────────────────────────────────────

    def dead_load(self, material: str, thickness_m: float = 0.15) -> float:
        """Calculate dead load for a given material and thickness.

        คำนวณน้ำหนักบรรทุกคงที่ สำหรับวัสดุและความหนาที่กำหนด

        For materials with kN/m³ density:
            Load = density × thickness_m  (kN/m²)

        For area-based materials (brick, finish, etc.):
            Load = value (already in kN/m²)

        Args:
            material:    Material key / ชื่อวัสดุ
            thickness_m: Thickness in meters / ความหนา (เมตร)
                         Default 0.15 m (150 mm slab)

        Returns:
            Dead load in kN/m²

        Raises:
            ValueError: If material is not in MATERIAL_DENSITY
        """
        density = self.MATERIAL_DENSITY.get(material)
        if density is None:
            raise ValueError(
                f"Unknown material: '{material}'. "
                f"Supported: {list(self.MATERIAL_DENSITY.keys())}. / "
                f"ไม่รู้จักวัสดุ: '{material}'"
            )

        # Materials that are volume-based (kN/m³)
        volume_based = {"concrete", "steel"}

        if material in volume_based:
            return round(density * thickness_m, 4)
        else:
            # Area-based materials (already kN/m²)
            return round(density, 4)

    # ──────────────────────────────────────────────────────────────────────────

    def live_load(self, occupancy: str) -> float:
        """Get live load for occupancy type per วสท. 1001.

        ค่าน้ำหนักบรรทุกจรตามประเภทการใช้งาน ตาม วสท. 1001

        Args:
            occupancy: Occupancy key / ประเภทการใช้งาน

        Returns:
            Live load in kN/m²

        Raises:
            ValueError: If occupancy is not in LIVE_LOADS
        """
        load = self.LIVE_LOADS.get(occupancy)
        if load is None:
            raise ValueError(
                f"Unknown occupancy: '{occupancy}'. "
                f"Supported: {list(self.LIVE_LOADS.keys())}. / "
                f"ไม่รู้จักประเภทการใช้งาน: '{occupancy}'"
            )
        return load

    # ──────────────────────────────────────────────────────────────────────────

    def total_dead_load(self, components: Dict[str, float]) -> Dict[str, float]:
        """Calculate total dead load from multiple material components.

        คำนวณน้ำหนักบรรทุกคงที่รวมจากส่วนประกอบหลายชนิด

        Args:
            components: Dict of {material_name: thickness_m} or {material_name: count}
                        For area-based materials, use count=1.0

        Returns:
            Dictionary with:
                - total_dl:       Total dead load (kN/m²)
                - breakdown:      Per-component loads
        """
        breakdown: Dict[str, float] = {}
        total = 0.0

        for mat, thickness in components.items():
            load_val = self.dead_load(mat, thickness)
            breakdown[mat] = load_val
            total += load_val

        return {
            "total_dl": round(total, 4),
            "breakdown": {k: round(v, 4) for k, v in breakdown.items()},
        }

    # ──────────────────────────────────────────────────────────────────────────

    def wind_pressure(
        self,
        V: float = 25.0,
        Kz: float = 1.0,
        Kzt: float = 1.0,
        Kd: float = 0.85,
        Ke: float = 1.0,
        G: float = 0.85,
        Cp: float = 1.3,
        GCpi: float = 0.18,
    ) -> Dict[str, float]:
        """Compute simplified wind pressure per ASCE 7-22 Chapter 27.

        คำนวณแรงดันลมอย่างง่ายตาม ASCE 7-22 Chapter 27 และ วสท. 1003

        Formulas:
            Velocity pressure:  qz = 0.613 × Kz × Kzt × Kd × Ke × V²  (Pa)
            Design pressure:    p = qz × G × Cp - qz × GCpi  (Pa)

        Thai wind zones:
            Zone 1 (Bangkok):     V = 25 m/s (90 km/h) — วสท. 1003
            Zone 2 (Coastal):     V = 27-30 m/s
            Zone 3 (Southern):    V = 30-33 m/s

        Args:
            V:    Basic wind speed / ความเร็วลมพื้นฐาน (m/s)
            Kz:   Velocity pressure exposure factor / ปัจจัยความเร็วลมตามความสูง
            Kzt:  Topographic factor / ปัจจัยภูมิประเทศ
            Kd:   Wind directionality factor / ปัจจัยทิศทางลม (Default 0.85)
            Ke:   Ground elevation factor / ปัจจัยระดับความสูง
            G:    Gust effect factor / ปัจจัยลมกระโชก (Default 0.85)
            Cp:   External pressure coefficient / สัมประสิทธิ์แรงดันภายนอก
            GCpi: Internal pressure coefficient / สัมประสิทธิ์แรงดันภายใน

        Returns:
            Dictionary with:
                - qz:       Velocity pressure (Pa)
                - p_pos:    Design pressure — windward (Pa)
                - p_neg:    Design pressure — leeward (Pa)
                - p_net:    Net design pressure (Pa)
                - V_m_s:    Wind speed (m/s)
                - V_kmh:    Wind speed in km/h
        """
        # Velocity pressure (Pa)
        qz = 0.613 * Kz * Kzt * Kd * Ke * V * V  # Pa

        # Design pressures (Pa)
        p_pos = qz * G * Cp - qz * GCpi  # Windward
        p_neg = qz * G * (-0.5) - qz * GCpi  # Leeward (Cp = -0.5 typical)
        p_net = qz * G * Cp  # Net without internal

        V_kmh = V * 3.6  # m/s → km/h

        return {
            "qz_Pa": round(qz, 2),
            "qz_kPa": round(qz / 1000.0, 4),
            "p_pos_Pa": round(p_pos, 2),
            "p_neg_Pa": round(p_neg, 2),
            "p_net_Pa": round(p_net, 2),
            "V_m_s": V,
            "V_kmh": round(V_kmh, 1),
        }

    # ──────────────────────────────────────────────────────────────────────────

    def earthquake_base_shear(
        self,
        W: float,
        Sds: float = 0.3,
        R: float = 5.0,
        Ie: float = 1.0,
    ) -> Dict[str, float]:
        """Compute simplified seismic base shear per ASCE 7-22.

        คำนวณแรงแผ่นดินไหวฐานอย่างง่าย (Simplified)

        Formula:
            V = Sds × W / (R/Ie)
            where R/Ie ≥ 1.5

        Args:
            W:   Seismic weight / น้ำหนักแผ่นดินไหว (kN)
            Sds: Design spectral acceleration / ความเร่งสเปกตรัมออกแบบ (g)
                 Bangkok ≈ 0.15g, Chiang Mai ≈ 0.25g
            R:   Response modification coefficient / สัมประสิทธิ์การตอบสนอง
                 R=3 (ordinary moment frame), R=5 (special moment frame)
            Ie:  Importance factor / ปัจจัยความสำคัญ (Ie=1.0 standard)

        Returns:
            Dictionary with base shear and parameters
        """
        # R/Ie must be ≥ 1.5 per ASCE 7-22
        R_over_Ie = max(R / Ie, 1.5)

        V = Sds * W / R_over_Ie  # kN

        return {
            "V_base_shear_kN": round(V, 3),
            "Sds_g": Sds,
            "R": R,
            "Ie": Ie,
            "R_over_Ie": round(R_over_Ie, 2),
            "W_kN": W,
        }

    # ──────────────────────────────────────────────────────────────────────────

    def live_load_reduction(
        self,
        Kll: float = 1.0,
        A_t: float = 40.0,
        L0: float = 2.0,
    ) -> Dict[str, float]:
        """Compute live load reduction per ASCE 7-22 Section 4.7.

        คำนวณการลดน้ำหนักบรรทุกจร

        Formula:
            L = L0 × (0.25 + 4.57 / √(Kll×At))
            where L ≥ 0.5×L0 for members supporting one floor
                  L ≥ 0.4×L0 for members supporting two or more floors

        Args:
            Kll: Live load element factor / ปัจจัยองค์อาคาร
                 Interior column: 4.0, Edge column: 3.0, 1-way slab: 1.0
            A_t: Tributary area / พื้นที่รับน้ำหนัก (m²)
            L0:  Unreduced live load / น้ำหนักจรยังไม่ลด (kN/m²)

        Returns:
            Dictionary with reduced live load
        """
        if Kll * A_t <= 0:
            return {"L": L0, "L0": L0, "reduction_percent": 0.0}

        sqrt_term = math.sqrt(Kll * A_t)
        reduction_factor = 0.25 + 4.57 / sqrt_term

        # Minimum permitted
        min_factor = 0.5  # Members supporting one floor
        reduction_factor = max(reduction_factor, min_factor)

        # Cannot exceed L0
        reduction_factor = min(reduction_factor, 1.0)

        L = L0 * reduction_factor
        reduction_percent = (1.0 - reduction_factor) * 100.0

        return {
            "L": round(L, 4),
            "L0": L0,
            "reduction_factor": round(reduction_factor, 4),
            "reduction_percent": round(reduction_percent, 1),
            "Kll": Kll,
            "At_m2": A_t,
            "Kll_times_At": round(Kll * A_t, 1),
        }
