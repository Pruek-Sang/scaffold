"""Roof Truss Design (Steel/Wood) per AISC / ASCE 7.

การออกแบบโครงหลังคาเหล็ก/ไม้ — การวิเคราะห์โครงข้อหมุนอย่างง่าย
ใช้หลักการ Method of Joints สำหรับ Simple Fink/Howe truss

References:
    AISC 360-22 Chapter E — Compression members
    AISC 360-22 Chapter D — Tension members
    ASCE 7-22 Chapter 27 — Wind loads
    ASCE 7-22 Chapter 4 — Roof live loads
    มยผ. 1311 — มาตรฐานการออกแบบอาคารต้านทานแรงลม
"""

from __future__ import annotations

import math
from typing import Dict


class RoofTruss:
    """Roof Truss Design (Steel/Wood).

    ออกแบบโครงหลังคาเหล็ก/ไม้ วิเคราะห์แรงในชิ้นส่วนด้วยวิธี Method of Joints
    และตรวจสอบกำลังของหน้าตัดตามมาตรฐาน AISC / มาตรฐานไม้

    Typical Thai roof slope: 20-30 degrees.
    """

    PHI_COMPRESSION: float = 0.9
    """φ = 0.9 for compression (AISC 360-22 E1)"""

    PHI_TENSION: float = 0.9
    """φ = 0.9 for tension (AISC 360-22 D2) — Yielding"""

    def __init__(self, Fy: float = 250.0, E: float = 200000.0) -> None:
        """Initialize truss design with steel material properties.

        กำหนดคุณสมบัติวัสดุสำหรับออกแบบโครงหลังคา

        Args:
            Fy: Yield strength / กำลังคราก (MPa)
                SS400 = 250 MPa, SS540 = 295 MPa
            E:  Modulus of elasticity / มอดูลัสยืดหยุ่น (MPa)
                Steel = 200,000 MPa, Wood = ~10,000 MPa
        """
        self.Fy = Fy
        self.E = E

    # ──────────────────────────────────────────────────────────────────────────
    #  Geometry
    # ──────────────────────────────────────────────────────────────────────────

    def geometry(
        self,
        span_m: float,
        rise_m: float,
        n_panels: int = 4,
    ) -> Dict[str, float]:
        """Calculate basic truss geometry.

        คำนวณรูปทรงเรขาคณิตของโครงหลังคา

        Formulas:
            Panel width = span / n_panels
            Rafter length = √[(span/2)² + rise²]  (half-span to apex)
            Angle θ = arctan(rise / (span/2))

        Args:
            span_m:    Total span of truss / ระยะช่วงโครง (m)
            rise_m:    Rise (height) of truss at apex / ความสูงโครง (m)
            n_panels:  Number of bay panels on half of truss / จำนวนช่องต่อครึ่งโครง
                       Default 4 (total 8 panels for full truss)

        Returns:
            Dictionary with:
                - panel_width_m:   Width of one panel (m)
                - rafter_length_m: Length of top chord member / ระยะจันทัน (m)
                - angle_deg:       Roof pitch angle (degrees)
                - span_m:          Total span (m)
                - rise_m:          Rise (m)
                - n_panels:        Number of panels per side
        """
        half_span = span_m / 2.0
        panel_width_m = half_span / n_panels

        # Rafter length (top chord member)
        rafter_length_m = math.sqrt(half_span ** 2 + rise_m ** 2)

        # Roof pitch angle
        angle_deg = math.degrees(math.atan2(rise_m, half_span))

        return {
            "panel_width_m": round(panel_width_m, 3),
            "rafter_length_m": round(rafter_length_m, 3),
            "angle_deg": round(angle_deg, 2),
            "span_m": span_m,
            "rise_m": rise_m,
            "n_panels": n_panels,
            "half_span_m": half_span,
            "slope_ratio": f"1:{half_span / rise_m:.1f}" if rise_m > 0 else "flat",
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Dead Load
    # ──────────────────────────────────────────────────────────────────────────

    def dead_load(
        self,
        roof_area_m2: float,
        material: str = "metal_sheet",
        ceiling: bool = False,
        solar_panels_kW: float = 0.0,
    ) -> Dict[str, object]:
        """Calculate roof dead load per m² of roof surface area.

        คำนวณน้ำหนักบรรทุกคงที่ต่อพื้นที่หลังคา ตร.ม.

        Typical values (kN/m² of roof surface):
            Metal sheet:       0.05-0.10 kN/m²
            Roof tile (clay):  0.40-0.60 kN/m²
            Roof tile (concrete): 0.50-0.70 kN/m²
            Ceiling:          +0.15 kN/m²
            Solar panels:     +0.15 kN/m² per kW

        Args:
            roof_area_m2:    Total roof surface area / พื้นที่ผิวหลังคาทั้งหมด (m²)
            material:        Roof covering material / วัสดุมุงหลังคา
                             Options: 'metal_sheet', 'tile_clay', 'tile_concrete', 'shingle'
            ceiling:         Whether a ceiling is present / มีฝ้าเพดานหรือไม่
            solar_panels_kW: Installed solar capacity / กำลังการติดตั้งโซลาร์เซลล์ (kW)

        Returns:
            Dictionary with:
                - total_dead_load_kN:    Total dead load on roof (kN)
                - dead_load_per_m2:      Dead load per m² of roof area (kN/m²)
                - covering_load_kN_m2:   Roof covering component (kN/m²)
                - ceiling_kN_m2:         Ceiling contribution (kN/m²)
                - solar_kN_m2:           Solar panel contribution (kN/m²)
                - breakdown:             Itemized load components
        """
        # Roof covering weight per m²
        covering_weights: Dict[str, float] = {
            "metal_sheet": 0.08,
            "tile_clay": 0.50,
            "tile_concrete": 0.60,
            "shingle": 0.15,
        }
        covering_kN_m2 = covering_weights.get(material, 0.08)

        # Ceiling
        ceiling_kN_m2 = 0.15 if ceiling else 0.0

        # Solar panels: ~0.15 kN/m² per kW (very rough, typically ~15-20 kg/kW)
        solar_kN_m2 = 0.15 * solar_panels_kW / roof_area_m2 if roof_area_m2 > 0 else 0.0

        total_kN_m2 = covering_kN_m2 + ceiling_kN_m2 + solar_kN_m2
        total_kN = total_kN_m2 * roof_area_m2

        # Add truss self-weight estimate (~0.15-0.30 kN/m² for steel truss)
        truss_self_weight_kN_m2 = 0.20
        total_kN_m2 += truss_self_weight_kN_m2
        total_kN += truss_self_weight_kN_m2 * roof_area_m2

        return {
            "total_dead_load_kN": round(total_kN, 3),
            "dead_load_per_m2": round(total_kN_m2, 4),
            "covering_load_kN_m2": round(covering_kN_m2, 4),
            "ceiling_kN_m2": round(ceiling_kN_m2, 4),
            "solar_kN_m2": round(solar_kN_m2, 4),
            "truss_self_weight_kN_m2": truss_self_weight_kN_m2,
            "roof_area_m2": roof_area_m2,
            "material": material,
            "breakdown": {
                f"covering_{material}": round(covering_kN_m2, 4),
                "ceiling": round(ceiling_kN_m2, 4),
                "solar": round(solar_kN_m2, 4),
                "truss_self_weight": truss_self_weight_kN_m2,
            },
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Live Load
    # ──────────────────────────────────────────────────────────────────────────

    def live_load(self, roof_slope_deg: float) -> Dict[str, object]:
        """Calculate roof live load per ASCE 7-22 Section 4.9.

        คำนวณน้ำหนักบรรทุกจรหลังคาตาม ASCE 7

        Formula (ASCE 7-22 Table 4.9.1):
            Base roof live load Lr = 0.96 kN/m² (20 psf)
            Reduction for sloped roofs:
                For slopes > 14°:  R = 0.7 for θ ≥ 30°
                Interpolated linearly between 14° and 30°
            Reduced Lr = Lr × (1 - 0.7 × sin(θ))  [simplified slope factor]

        Args:
            roof_slope_deg: Roof slope / ความลาดเอียงหลังคา (degrees)

        Returns:
            Dictionary with:
                - Lr_kN_m2:          Reduced roof live load (kN/m²)
                - Lr_base_kN_m2:     Base roof live load (0.96 kN/m²)
                - slope_reduction_factor: Reduction factor applied
                - roof_slope_deg:    Given slope
        """
        Lr_base = 0.96  # kN/m² (20 psf)
        slope_rad = math.radians(roof_slope_deg)

        # Slope reduction: ASCE 7-22 Section 4.9.2
        # R = 0.7 for slopes ≥ 30°, 1.0 for slopes ≤ 14°, linear between
        if roof_slope_deg >= 30.0:
            reduction = 0.7
        elif roof_slope_deg <= 14.0:
            reduction = 1.0
        else:
            # Linear interpolation 14°→1.0, 30°→0.7
            reduction = 1.0 - 0.3 * (roof_slope_deg - 14.0) / 16.0

        Lr_kN_m2 = Lr_base * reduction

        return {
            "Lr_kN_m2": round(Lr_kN_m2, 4),
            "Lr_base_kN_m2": Lr_base,
            "slope_reduction_factor": round(reduction, 4),
            "roof_slope_deg": roof_slope_deg,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Wind Load
    # ──────────────────────────────────────────────────────────────────────────

    def wind_load(
        self,
        V_ms: float = 25.0,
        roof_slope_deg: float = 25.0,
        building_height_m: float = 6.0,
    ) -> Dict[str, object]:
        """Calculate wind uplift/suction on roof per ASCE 7-22 / มยผ.1311.

        คำนวณแรงดันลมยก/ดูดบนหลังคา ตาม ASCE 7 / มยผ.1311

        Formula:
            qz = 0.613 × Kz × Kzt × Kd × Ke × V²  (Pa)
            Kz = 2.01 × (z/zg)^(2/α)  (Exposure B)
            p = qz × G × Cp  (Pa)

            Cp for roof (gable) per ASCE 7-22 Figure 27.3-1:
                θ ≤ 10°:  Cp = -0.9 (windward), -0.5 (leeward)
                θ ≥ 30°:  Cp = -0.3 (windward), -0.5 (leeward)
                Interpolated between 10° and 30°
            Uplift coefficient: C_p_up = -1.3 for edge/zones (simplified)

        Args:
            V_ms:              Basic wind speed / ความเร็วลมพื้นฐาน (m/s)
                               Bangkok Zone 1: 25 m/s (90 km/h)
            roof_slope_deg:    Roof slope / ความลาดเอียงหลังคา (degrees)
            building_height_m: Mean roof height / ความสูงอาคาร (m)

        Returns:
            Dictionary with:
                - qz_Pa:             Velocity pressure at mean roof height (Pa)
                - qz_kPa:            Velocity pressure (kPa)
                - Cp_windward:       External pressure coefficient — windward
                - Cp_leeward:        External pressure coefficient — leeward
                - p_windward_kPa:    Design pressure — windward (kPa)
                - p_leeward_kPa:     Design pressure — leeward (kPa)
                - p_uplift_edge_kPa: Edge uplift pressure (kPa)
                - p_uplift_interior_kPa: Interior uplift pressure (kPa)
                - V_ms:              Wind speed used (m/s)
        """
        # Exposure B — urban/suburban terrain
        alpha = 7.0  # Exposure B
        zg = 365.76  # m (1200 ft)

        # Velocity pressure exposure coefficient at mean roof height (ASCE 7-22 26.10.1)
        z_m = max(building_height_m, 4.5)  # minimum 4.5 m
        Kz = 2.01 * (z_m / zg) ** (2.0 / alpha)

        Kzt = 1.0  # Topographic factor (flat terrain)
        Kd = 0.85  # Wind directionality (buildings)
        Ke = 1.0  # Ground elevation factor (low elevation)
        G = 0.85  # Gust effect (rigid structure)

        # Velocity pressure
        qz_Pa = 0.613 * Kz * Kzt * Kd * Ke * V_ms * V_ms
        qz_kPa = qz_Pa / 1000.0

        # External pressure coefficients for gable roof (ASCE 7-22 Fig 27.3-1)
        if roof_slope_deg <= 10.0:
            Cp_windward = -0.9
        elif roof_slope_deg >= 30.0:
            Cp_windward = -0.3
        else:
            # Linear interpolation
            Cp_windward = -0.9 + 0.6 * (roof_slope_deg - 10.0) / 20.0

        Cp_leeward = -0.5  # Leeward side (typical for gable)

        # Uplift coefficients (simplified/ conservative per ASCE 7 Fig 27.3-1)
        Cp_uplift_edge = -1.3  # Edge zone
        Cp_uplift_interior = -0.9  # Interior zone

        # Design pressures
        p_windward_kPa = qz_kPa * G * Cp_windward
        p_leeward_kPa = qz_kPa * G * Cp_leeward
        p_uplift_edge_kPa = qz_kPa * G * Cp_uplift_edge
        p_uplift_interior_kPa = qz_kPa * G * Cp_uplift_interior

        return {
            "qz_Pa": round(qz_Pa, 2),
            "qz_kPa": round(qz_kPa, 4),
            "Kz": round(Kz, 4),
            "Cp_windward": round(Cp_windward, 3),
            "Cp_leeward": round(Cp_leeward, 3),
            "p_windward_kPa": round(p_windward_kPa, 4),
            "p_leeward_kPa": round(p_leeward_kPa, 4),
            "p_uplift_edge_kPa": round(p_uplift_edge_kPa, 4),
            "p_uplift_interior_kPa": round(p_uplift_interior_kPa, 4),
            "V_ms": V_ms,
            "V_kmh": round(V_ms * 3.6, 1),
            "building_height_m": building_height_m,
            "roof_slope_deg": roof_slope_deg,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Axial Force — Top Chord (Simplified)
    # ──────────────────────────────────────────────────────────────────────────

    def axial_force_top_chord(
        self,
        total_load_kN: float,
        span_m: float,
        rise_m: float,
    ) -> Dict[str, float]:
        """Compute maximum compression in top chord using simplified truss model.

        คำนวณแรงอัดสูงสุดในจันทัน (Top Chord) อย่างง่าย

        Simplification for a symmetric Pratt/Howe/Fink truss under uniform vertical load:
            Maximum top chord force occurs near the ridge support.
            Approximate: C_max = (w × span) / (8 × tan(θ))  [horizontal component]
            More precisely:  C_max = total_load_kN × span_m / (8 × rise_m)  (as axial)

        This is a conservative estimate for preliminary design.

        Args:
            total_load_kN: Total factored vertical load on one truss (kN) /
                          น้ำหนักบรรทุกออกแบบรวมต่อโครง (kN)
            span_m:        Truss span / ระยะช่วงโครง (m)
            rise_m:        Truss rise at apex / ความสูงโครง (m)

        Returns:
            Dictionary with:
                - C_max_kN:       Maximum top chord compression (kN)
                - theta_deg:      Roof slope (degrees)
                - formula:        Description of approximation used
        """
        if rise_m <= 0 or span_m <= 0:
            return {
                "C_max_kN": 0.0,
                "theta_deg": 0.0,
                "formula": "Invalid span or rise",
            }

        theta_rad = math.atan2(rise_m, span_m / 2.0)
        theta_deg = math.degrees(theta_rad)

        # C_max ≈ total_load × span / (8 × rise) — from resolving forces at ridge
        C_max_kN = total_load_kN * span_m / (8.0 * rise_m)

        return {
            "C_max_kN": round(C_max_kN, 3),
            "theta_deg": round(theta_deg, 2),
            "total_load_kN": total_load_kN,
            "span_m": span_m,
            "rise_m": rise_m,
            "formula": "C_max = P_total × span / (8 × rise) — approximate top chord compression",
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Member Check (Steel)
    # ──────────────────────────────────────────────────────────────────────────

    def member_check(
        self,
        axial_force_kN: float,
        length_mm: float,
        section_type: str = "c_channel_100x50",
    ) -> Dict[str, object]:
        """Check steel member for axial compression/tension per AISC 360-22.

        ตรวจสอบกำลังชิ้นส่วนเหล็กรับแรงอัด/แรงดึงตาม AISC 360

        Compression (AISC E3):
            Slenderness ratio: KL/r
            Fcr = [0.658^(Fy/Fe)] × Fy   if Fe ≥ 0.44 Fy  (inelastic)
            Fcr = 0.877 × Fe              if Fe < 0.44 Fy  (elastic)
            Fe = π² × E / (KL/r)²
            φPn = φ × Fcr × Ag

        Tension — Yielding (AISC D2):
            φPn = φ × Fy × Ag

        Provided steel sections:
            'c_channel_100x50': C100×50×5, Ag≈850 mm², rx≈25mm, ry≈12mm
            'c_channel_125x65': C125×65×6, Ag≈1200 mm², rx≈32mm, ry≈15mm
            'c_channel_150x75': C150×75×6.5, Ag≈1700 mm², rx≈38mm, ry≈18mm
            'square_hss_50x50': HSS 50×50×3, Ag≈480 mm², rx≈19mm
            'square_hss_75x75': HSS 75×75×3, Ag≈860 mm², rx≈29mm
            'square_hss_100x100': HSS 100×100×3.2, Ag≈1220 mm², rx≈39mm
            'angle_50x50x5': L 50×50×5, Ag≈480 mm², rx≈15mm
            'angle_65x65x6': L 65×65×6, Ag≈750 mm², rx≈20mm

        Args:
            axial_force_kN: Factored axial force / แรงตามแนวแกนออกแบบ (kN)
                            Positive = compression, Negative = tension
            length_mm:      Unbraced length of member / ความยาวชิ้นส่วน (mm)
            section_type:   Section designation (see docstring) / ชื่อหน้าตัด

        Returns:
            Dictionary with:
                - phi_Pn:          Design axial strength (kN)
                - Pn_nominal:      Nominal axial strength (kN)
                - KL_over_r:       Slenderness ratio KL/r (governing axis)
                - Fcr:             Critical stress — compression (MPa)
                - phi:             Strength reduction factor
                - Ag_mm2:          Gross area of section (mm²)
                - r_min_mm:        Minimum radius of gyration (mm)
                - mode:            'compression' or 'tension'
                - is_adequate:     Whether φPn ≥ |axial_force|
                - utilization:     Load/capacity ratio
                - status:          'ok' or 'fail'
                - recommendation:  Member design recommendation
        """
        # Section database
        sections: Dict[str, Dict[str, float]] = {
            "c_channel_100x50": {"Ag": 850.0, "rx": 25.0, "ry": 12.0},
            "c_channel_125x65": {"Ag": 1200.0, "rx": 32.0, "ry": 15.0},
            "c_channel_150x75": {"Ag": 1700.0, "rx": 38.0, "ry": 18.0},
            "square_hss_50x50": {"Ag": 480.0, "rx": 19.0, "ry": 19.0},
            "square_hss_75x75": {"Ag": 860.0, "rx": 29.0, "ry": 29.0},
            "square_hss_100x100": {"Ag": 1220.0, "rx": 39.0, "ry": 39.0},
            "angle_50x50x5": {"Ag": 480.0, "rx": 15.0, "ry": 15.0},
            "angle_65x65x6": {"Ag": 750.0, "rx": 20.0, "ry": 20.0},
        }

        sec = sections.get(section_type)
        if sec is None:
            return {
                "phi_Pn": 0.0,
                "Pn_nominal": 0.0,
                "KL_over_r": 0.0,
                "Fcr": 0.0,
                "phi": 0.0,
                "Ag_mm2": 0.0,
                "r_min_mm": 0.0,
                "mode": "unknown",
                "is_adequate": False,
                "utilization": 0.0,
                "status": "unknown_section",
                "recommendation": f"Unknown section: '{section_type}'. / ไม่รู้จักหน้าตัด",
            }

        Ag = sec["Ag"]
        r_min = min(sec["rx"], sec["ry"])  # Governing slenderness

        K = 1.0  # Effective length factor (pinned ends for truss)
        KL_over_r = K * length_mm / r_min

        Pu_abs = abs(axial_force_kN)

        if axial_force_kN >= 0:
            # Compression
            phi = self.PHI_COMPRESSION
            E = self.E
            Fy = self.Fy

            # Euler buckling stress
            Fe = math.pi ** 2 * E / (KL_over_r ** 2) if KL_over_r > 0 else float("inf")

            # AISC E3: Fcr
            if Fe >= 0.44 * Fy:
                Fcr = (0.658 ** (Fy / Fe)) * Fy
            else:
                Fcr = 0.877 * Fe

            # Nominal strength (N → kN)
            Pn_N = Fcr * Ag
            Pn_kN = Pn_N / 1e3
            phi_Pn_kN = phi * Pn_kN

            mode = "compression"

            # Slenderness limit: KL/r ≤ 200 (AISC E1)
            slenderness_ok: bool = KL_over_r <= 200.0

        else:
            # Tension — Yielding governs (AISC D2-1)
            phi = self.PHI_TENSION

            # Nominal tensile yielding strength (N → kN)
            Pn_kN = self.Fy * Ag / 1e3
            phi_Pn_kN = phi * Pn_kN

            Fcr = self.Fy
            mode = "tension"

            # Slenderness limit for tension members: KL/r ≤ 300 (AISC D1)
            slenderness_ok = KL_over_r <= 300.0

        is_adequate: bool = phi_Pn_kN >= Pu_abs - 1e-6
        utilization = Pu_abs / phi_Pn_kN if phi_Pn_kN > 0 else float("inf")

        if is_adequate and slenderness_ok:
            status = "ok"
            recommendation = (
                f"{section_type}: φPn={phi_Pn_kN:.1f} kN ≥ Pu={Pu_abs:.1f} kN ({utilization:.1%}), "
                f"KL/r={KL_over_r:.1f}. OK. / "
                f"หน้าตัด {section_type} ผ่าน"
            )
        else:
            issues = []
            if not is_adequate:
                issues.append(f"φPn={phi_Pn_kN:.1f} kN < Pu={Pu_abs:.1f} kN")
            if not slenderness_ok:
                issues.append(f"KL/r={KL_over_r:.1f} exceeds limit")
            status = "fail"
            recommendation = (
                f"FAIL: {', '.join(issues)}. "
                f"Try larger section or reduce unsupported length. / "
                f"ไม่ผ่าน: เลือกหน้าตัดใหญ่ขึ้นหรือลดความยาว"
            )

        return {
            "phi_Pn": round(phi_Pn_kN, 3),
            "Pn_nominal": round(Pn_kN, 3),
            "KL_over_r": round(KL_over_r, 2),
            "Fcr_MPa": round(Fcr, 2),
            "phi": phi,
            "Ag_mm2": Ag,
            "r_min_mm": r_min,
            "mode": mode,
            "axial_force_kN": round(axial_force_kN, 3),
            "length_mm": length_mm,
            "section_type": section_type,
            "is_adequate": is_adequate,
            "slenderness_ok": slenderness_ok,
            "utilization": round(utilization, 4),
            "status": status,
            "recommendation": recommendation,
        }
