"""Retaining Wall Design (Cantilever Type) per ACI 318-19 / Rankine Theory.

การออกแบบกำแพงกันดินคอนกรีตเสริมเหล็ก แบบ cantilever
ด้วยทฤษฎีแรงดันดินของ Rankine

References:
    Rankine Earth Pressure Theory (1857)
    ACI 318-19 Chapter 13 — Earth Retaining Structures
    ACI 318-19 Chapter 9 — Flexure
    ACI 318-19 Chapter 22 — Shear
    วสท. 1008 — มาตรฐานการออกแบบอาคารคอนกรีตเสริมเหล็ก
    มยผ. 1311 — มาตรฐานการออกแบบอาคารต้านทานแรงลม (for seismic surcharge)
"""

from __future__ import annotations

import math
from typing import Dict


class RetainingWall:
    """Cantilever Retaining Wall Design.

    ออกแบบกำแพงกันดินแบบ Cantilever คอนกรีตเสริมเหล็ก
    คำนวณแรงดันดินด้วย Rankine Active Theory

    Components:
        - Stem: Vertical wall cantilever from base
        - Heel: Base slab behind the stem
        - Toe:  Base slab in front of the stem
    """

    PHI_FLEXURE: float = 0.9
    """φ = 0.9 for flexure (ACI 21.2.1)"""

    PHI_SHEAR: float = 0.75
    """φ = 0.75 for shear (ACI 21.2.1)"""

    LAMBDA: float = 1.0
    """λ = 1.0 for normal weight concrete (ACI 19.2.1.1)"""

    def __init__(
        self,
        f_c: float = 24.0,
        fy: float = 400.0,
        soil_unit_wt: float = 18.0,
        soil_friction_angle_deg: float = 30.0,
        soil_cohesion_kPa: float = 0.0,
    ) -> None:
        """Initialize retaining wall with material and soil properties.

        กำหนดคุณสมบัติวัสดุและดินสำหรับออกแบบกำแพงกันดิน

        Args:
            f_c: Concrete compressive strength / กำลังอัดคอนกรีต (MPa)
            fy: Steel yield strength / กำลังครากเหล็กเสริม (MPa)
            soil_unit_wt: Unit weight of retained soil / หน่วยน้ำหนักดิน (kN/m³)
                          18.0 kN/m³ (typical fill), 20.0 (saturated)
            soil_friction_angle_deg: Internal friction angle of soil / มุมเสียดทานภายในดิน (°)
                                    30° (typical sand), 0° (saturated clay - undrained)
            soil_cohesion_kPa: Cohesion of soil / แรงยึดเหนี่ยวของดิน (kPa)
                               0 kPa (sand), 20-50 kPa (stiff clay)
        """
        self.f_c = f_c
        self.fy = fy
        self.soil_unit_wt = soil_unit_wt
        self.phi_deg = soil_friction_angle_deg
        self.cohesion_kPa = soil_cohesion_kPa

    # ──────────────────────────────────────────────────────────────────────────
    #  Active Earth Pressure
    # ──────────────────────────────────────────────────────────────────────────

    def active_earth_pressure(
        self,
        H_m: float,
        surcharge_kPa: float = 0.0,
    ) -> Dict[str, object]:
        """Compute active earth pressure per Rankine theory.

        คำนวณแรงดันดินด้าน Active ตามทฤษฎี Rankine

        Formulas:
            Ka = tan²(45° - φ/2)   (Rankine active coefficient)
            σ_h = Ka × γ × z       (triangular distribution, kPa)
            Pa_triangle = ½ × Ka × γ × H²   (kN/m of wall length)
            Pa_surcharge = Ka × q × H       (kN/m — surcharge)

        Total active thrust (per meter of wall):
            Pa_total = Pa_triangle + Pa_surcharge
            y_triangle = H/3 from base (for triangular portion)
            y_surcharge = H/2 from base (for surcharge portion)
            y_resultant = Σ(P × y) / Σ(P)

        Args:
            H_m: Total height of retained soil / ความสูงดินที่ถม (m)
                 Measured from base of wall to top of backfill
            surcharge_kPa: Uniform surcharge on retained soil surface /
                           น้ำหนักบรรทุกเพิ่มบนผิวดิน (kPa)
                           Typical: 10 kPa (parking), 20 kPa (traffic)

        Returns:
            Dictionary with:
                - Ka:                Rankine active coefficient
                - Pa_triangle_kN:    Active thrust — triangular (kN/m)
                - Pa_surcharge_kN:   Active thrust — surcharge (kN/m)
                - Pa_total_kN:       Total active thrust (kN/m)
                - y_triangle_m:      Application height of triangle (m from base)
                - y_surcharge_m:     Application height of surcharge (m from base)
                - y_resultant_m:     Resultant application height (m from base)
                - pressure_at_base_kPa: Horizontal pressure at base (kPa)
        """
        phi_rad = math.radians(self.phi_deg)

        # Rankine active coefficient
        Ka = math.tan(math.pi / 4.0 - phi_rad / 2.0) ** 2

        if Ka <= 0 or Ka > 1.0:
            Ka = max(Ka, 0.01)  # Sanity clamp

        # Triangular soil pressure distribution
        Pa_triangle_kN = 0.5 * Ka * self.soil_unit_wt * H_m * H_m  # kN/m

        # Surcharge pressure
        Pa_surcharge_kN = Ka * surcharge_kPa * H_m  # kN/m

        Pa_total_kN = Pa_triangle_kN + Pa_surcharge_kN

        # Point of application from base
        y_triangle_m = H_m / 3.0
        y_surcharge_m = H_m / 2.0

        if Pa_total_kN > 0:
            y_resultant_m = (
                Pa_triangle_kN * y_triangle_m + Pa_surcharge_kN * y_surcharge_m
            ) / Pa_total_kN
        else:
            y_resultant_m = 0.0

        # Horizontal pressure at base
        pressure_at_base_kPa = Ka * self.soil_unit_wt * H_m + Ka * surcharge_kPa

        return {
            "Ka": round(Ka, 4),
            "Pa_triangle_kN_m": round(Pa_triangle_kN, 4),
            "Pa_surcharge_kN_m": round(Pa_surcharge_kN, 4),
            "Pa_total_kN_m": round(Pa_total_kN, 4),
            "y_triangle_m_from_base": round(y_triangle_m, 3),
            "y_surcharge_m_from_base": round(y_surcharge_m, 3),
            "y_resultant_m_from_base": round(y_resultant_m, 3),
            "pressure_at_base_kPa": round(pressure_at_base_kPa, 3),
            "phi_deg": self.phi_deg,
            "soil_unit_wt_kN_m3": self.soil_unit_wt,
            "surcharge_kPa": surcharge_kPa,
            "H_m": H_m,
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Overturning Check
    # ──────────────────────────────────────────────────────────────────────────

    def overturning_check(
        self,
        Pa_kN: float,
        y_pa_m: float,
        wall_weight_kN: float,
        x_wall_m: float,
        base_width_m: float,
    ) -> Dict[str, object]:
        """Check factor of safety against overturning.

        ตรวจสอบความปลอดภัยด้านการพลิกคว่ำ

        Formulas:
            Overturning moment:  Mo = Pa × y_pa
            Resisting moment:    Mr = Σ(W × x_lever)
            FS_overturning = Mr / Mo

        Required FS:
            ASD:  FS ≥ 1.5
            LRFD: FS ≥ 2.0  (more conservative)

        The resisting moment from the wall weight is about the toe of the base.

        Args:
            Pa_kN:        Total active thrust / แรงดันดินรวม (kN/m wall length)
            y_pa_m:       Height of application from base (m) / ความสูงจากฐาน
            wall_weight_kN: Self-weight of wall + soil on heel / น้ำหนักรวม (kN/m)
            x_wall_m:     Horizontal distance from toe to wall weight centroid /
                          ระยะจากปลายเท้าถึงจุดศูนย์ถ่วงของน้ำหนัก (m)
            base_width_m: Total base width from toe to heel / ความกว้างฐาน (m)

        Returns:
            Dictionary with:
                - Mo_kNm:          Overturning moment (kN·m/m)
                - Mr_kNm:          Resisting moment (kN·m/m)
                - FS_overturning:  Factor of safety
                - FS_required:     Minimum required FS (1.5)
                - is_adequate:     Whether FS ≥ 1.5
                - status:          'ok' or 'overturning_fail'
        """
        # Overturning moment
        Mo_kNm = Pa_kN * y_pa_m

        # Resisting moment (about toe)
        Mr_kNm = wall_weight_kN * x_wall_m

        # Factor of safety
        if Mo_kNm > 0:
            FS = Mr_kNm / Mo_kNm
        else:
            FS = float("inf")

        FS_required = 1.5  # ASD minimum

        is_adequate: bool = FS >= FS_required - 1e-6

        return {
            "Mo_kNm_m": round(Mo_kNm, 3),
            "Mr_kNm_m": round(Mr_kNm, 3),
            "FS_overturning": round(FS, 3),
            "FS_required": FS_required,
            "is_adequate": is_adequate,
            "status": "ok" if is_adequate else "overturning_fail",
            "recommendation": (
                f"Overturning FS={FS:.3f} {'≥' if is_adequate else '<'} {FS_required}. "
                f"{'Increase base width.' if not is_adequate else 'Base width adequate.'} / "
                f"{'เพิ่มความกว้างฐาน' if not is_adequate else 'ฐานกว้างเพียงพอ'}"
            ),
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Sliding Check
    # ──────────────────────────────────────────────────────────────────────────

    def sliding_check(
        self,
        Pa_horizontal_kN: float,
        W_total_kN: float,
        base_friction_coefficient: float = 0.45,
        passive_resistance_kN: float = 0.0,
    ) -> Dict[str, object]:
        """Check factor of safety against sliding.

        ตรวจสอบความปลอดภัยด้านการเลื่อนไถล

        Formula:
            FS_sliding = (W_total × μ + Pp) / Pa_horizontal

        Where:
            μ = tan(δ) ≈ tan(2/3 × φ)  (concrete-soil friction)
            Typical μ = 0.30-0.55 (concrete on sand/silt)

        Required FS: ≥ 1.5 (ASD)

        Args:
            Pa_horizontal_kN:   Horizontal component of active thrust (kN/m)
                                For vertical stem: Pa_h = Pa (horizontal thrust)
            W_total_kN:         Total vertical force from wall + soil (kN/m)
            base_friction_coefficient: Friction coefficient μ between base and soil /
                                       สัมประสิทธิ์แรงเสียดทานฐานราก-ดิน
                                       Typical: 0.45 (sand), 0.35 (clay)
            passive_resistance_kN: Passive earth pressure at toe (kN/m)
                                   Can be neglected for conservative design

        Returns:
            Dictionary with:
                - FS_sliding:        Factor of safety against sliding
                - sliding_resistance_kN: Total resisting force (kN/m)
                - Pa_horizontal_kN:  Driving force (kN/m)
                - base_mu:           Friction coefficient used
                - passive_kN:        Passive resistance included
                - is_adequate:       Whether FS ≥ 1.5
                - status:            'ok' or 'sliding_fail'
        """
        # Sliding resistance
        friction_resistance_kN = W_total_kN * base_friction_coefficient
        total_resistance_kN = friction_resistance_kN + passive_resistance_kN

        if Pa_horizontal_kN > 0:
            FS = total_resistance_kN / Pa_horizontal_kN
        else:
            FS = float("inf")

        FS_required = 1.5

        is_adequate: bool = FS >= FS_required - 1e-6

        return {
            "FS_sliding": round(FS, 3),
            "FS_required": FS_required,
            "sliding_resistance_kN": round(total_resistance_kN, 3),
            "friction_resistance_kN": round(friction_resistance_kN, 3),
            "passive_resistance_kN": round(passive_resistance_kN, 3),
            "Pa_horizontal_kN": round(Pa_horizontal_kN, 3),
            "W_total_kN_m": round(W_total_kN, 3),
            "base_mu": base_friction_coefficient,
            "is_adequate": is_adequate,
            "status": "ok" if is_adequate else "sliding_fail",
            "recommendation": (
                f"Sliding FS={FS:.3f} {'≥' if is_adequate else '<'} {FS_required}. "
                f"{'OK — base friction adequate.' if is_adequate else 'Add shear key or increase base width. / เพิ่มฐานหรือ Shear key'}"
            ),
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Bearing Pressure (Eccentricity Check)
    # ──────────────────────────────────────────────────────────────────────────

    def bearing_pressure(
        self,
        W_total_kN: float,
        Mr_kNm: float,
        Mo_kNm: float,
        base_width_m: float,
        base_length_m: float = 1.0,
    ) -> Dict[str, object]:
        """Check bearing pressure under footing per Meyerhof / ACI 318.

        ตรวจสอบแรงดันใต้ฐานรากและความเยื้องศูนย์

        Formulas:
            Net moment:  M_net = Mr - Mo
            Eccentricity:  e = M_net / W_total
            Maximum bearing pressure:
                e ≤ B/6:  q_max = W/(B×L) + 6M/(B²×L)  (trapezoidal)
                          q_min = W/(B×L) - 6M/(B²×L)  (≥ 0 for no tension)
                e > B/6:  q_max = 2×W / (3×L×(B/2 - e))  (triangular — tension occurs)
                          q_min = 0

        Args:
            W_total_kN:    Total vertical load (kN/m length)
            Mr_kNm:        Resisting moment about toe (kN·m/m)
            Mo_kNm:        Overturning moment about toe (kN·m/m)
            base_width_m:  Base width B (m) — from toe to heel
            base_length_m: Base length L (m) along wall — default 1.0 (per m)

        Returns:
            Dictionary with:
                - e_m:             Eccentricity (m)
                - B_over_6:        B/6 limit (m)
                - q_max_kPa:       Maximum bearing pressure (kPa)
                - q_min_kPa:       Minimum bearing pressure (kPa)
                - pressure_distribution: 'trapezoidal' or 'triangular (tension)'
                - is_adequate:     Whether e ≤ B/6 (no tension)
                - status:          'ok' or 'tension_at_heel'
        """
        B = base_width_m
        L = base_length_m

        # Net moment (resisting - overturning)
        M_net_kNm = Mr_kNm - Mo_kNm

        # Eccentricity
        if W_total_kN > 0:
            e_m = M_net_kNm / W_total_kN
        else:
            e_m = 0.0

        B_over_6 = B / 6.0

        if e_m <= B_over_6:
            # Full base in compression — trapezoidal distribution
            A = B * L
            S = L * B * B / 6.0

            q_max_kPa = (W_total_kN / A) + (abs(M_net_kNm) / S)
            q_min_kPa = (W_total_kN / A) - (abs(M_net_kNm) / S)

            distribution = "trapezoidal"
            tension_ok: bool = q_min_kPa >= 0
        else:
            # Tension at heel — triangular distribution per Meyerhof
            # Effective width: B' = B - 2×e
            B_eff = B - 2.0 * e_m
            if B_eff <= 0:
                B_eff = B / 3.0  # Extreme case

            q_max_kPa = 2.0 * W_total_kN / (3.0 * L * (B / 2.0 - e_m))
            q_min_kPa = 0.0

            distribution = "triangular (tension zone)"
            tension_ok = False

        is_adequate: bool = tension_ok

        return {
            "e_m": round(e_m, 4),
            "B_over_6": round(B_over_6, 4),
            "B_eff_m": round(B - 2.0 * e_m if e_m > B_over_6 else B, 4),
            "q_max_kPa": round(q_max_kPa, 3),
            "q_min_kPa": round(q_min_kPa, 3),
            "pressure_distribution": distribution,
            "W_total_kN": W_total_kN,
            "M_net_kNm_m": round(M_net_kNm, 3),
            "is_adequate": is_adequate,
            "status": "ok" if is_adequate else "tension_at_heel",
            "recommendation": (
                f"Bearing: e={e_m:.3f}m (B/6={B_over_6:.3f}m), "
                f"q_max={q_max_kPa:.1f} kPa, q_min={q_min_kPa:.1f} kPa. "
                f"{'No tension — adequate.' if is_adequate else 'TENSION at heel — increase base width. / ดินยกตัว — เพิ่มฐาน'}"
            ),
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Stem Design (Flexure)
    # ──────────────────────────────────────────────────────────────────────────

    def stem_design(
        self,
        Mu_kNm: float,
        stem_thickness_mm: float,
        effective_depth_mm: float,
    ) -> Dict[str, object]:
        """Design vertical reinforcement in stem per ACI 318-19 flexure.

        ออกแบบเหล็กเสริมแนวตั้งในกำแพงกันดิน (ด้านรับแรงดึง)

        The stem acts as a cantilever from the base. Mu at the base is the
        maximum design moment. Same flexural formula as beam/footing.

        Formula:
            As × fy
            a = ──────────
                 0.85 × f'c × b

            Mu = φ × As × fy × (d - a/2)   where φ = 0.9

        Minimum reinforcement per ACI 9.6.1.2 for temperature/shrinkage:
            ρ_min = max(0.25√f'c/fy, 1.4/fy)

        Args:
            Mu_kNm:            Design moment at base of stem / โมเมนต์ดัดที่ฐานกำแพง (kN·m/m)
            stem_thickness_mm: Stem thickness / ความหนากำแพง (mm)
            effective_depth_mm: Effective depth to vertical reinforcement /
                                ระยะประสิทธิผลถึงเหล็กเสริมแนวตั้ง (mm)

        Returns:
            Dictionary with:
                - As_req:        Required steel area per meter (mm²/m)
                - As_min:        Minimum steel area (mm²/m)
                - As_max:        Maximum steel area (mm²/m)
                - rho:           Reinforcement ratio (per meter)
                - phi_Mn:        Design moment capacity (kN·m/m)
                - a:             Stress block depth (mm)
                - bar_recommendation: Suggested bar and spacing
                - is_adequate:   Whether φMn ≥ Mu
                - status:        'ok' or 'flexural_fail'
        """
        phi = self.PHI_FLEXURE
        fc = self.f_c
        fy = self.fy
        b = 1000.0  # Design per 1 m width

        Mu_Nmm = Mu_kNm * 1e6

        # Minimum reinforcement
        rho_min = max(0.25 * math.sqrt(fc) / fy, 1.4 / fy)

        # Maximum for tension-controlled (same as beam)
        beta1 = 0.85 if fc <= 28.0 else max(0.85 - 0.05 * (fc - 28.0) / 7.0, 0.65)
        rho_max = 0.85 * beta1 * fc / fy * (0.003 / (0.003 + 0.005))

        # Solve quadratic for As
        A_coeff = -phi * fy * fy / (1.7 * fc * b)
        B_coeff = phi * fy * effective_depth_mm
        C_coeff = -Mu_Nmm

        discriminant = B_coeff * B_coeff - 4.0 * A_coeff * C_coeff

        if discriminant < 0:
            rho = rho_max
            As_req = rho * b * effective_depth_mm
        else:
            As_req = (-B_coeff + math.sqrt(discriminant)) / (2.0 * A_coeff)
            if As_req < 0:
                As_req = rho_min * b * effective_depth_mm
            rho = As_req / (b * effective_depth_mm)

        As_min = rho_min * b * effective_depth_mm
        As_max = rho_max * b * effective_depth_mm

        if As_req < As_min:
            As_req = As_min
            rho = As_req / (b * effective_depth_mm)

        if As_req > As_max:
            As_req = As_max
            rho = As_req / (b * effective_depth_mm)

        # Stress block depth
        a = As_req * fy / (0.85 * fc * b)

        # Design moment capacity
        phi_Mn_Nmm = phi * As_req * fy * (effective_depth_mm - a / 2.0)
        phi_Mn_kNm = phi_Mn_Nmm / 1e6

        is_adequate: bool = phi_Mn_kNm >= Mu_kNm - 1e-6

        # Bar spacing recommendation (mm)
        bar_sizes = [
            ("DB12", 113.1),
            ("DB16", 201.1),
            ("DB20", 314.2),
            ("DB25", 490.9),
        ]
        best_bar = "DB12"
        best_spacing = 200.0
        for label, area_mm2 in bar_sizes:
            spacing = b / (max(As_req, 1.0) / area_mm2)
            if 100.0 <= spacing <= 300.0:
                best_bar = label
                best_spacing = round(spacing, 0)
                break
            elif spacing > 300.0 and area_mm2 < 200.0:
                best_bar = label
                best_spacing = 300.0  # Max spacing

        return {
            "As_req": round(As_req, 2),
            "As_min": round(As_min, 2),
            "As_max": round(As_max, 2),
            "rho": round(rho, 6),
            "rho_min": round(rho_min, 6),
            "rho_max": round(rho_max, 6),
            "a": round(a, 2),
            "phi_Mn": round(phi_Mn_kNm, 3),
            "Mu": round(Mu_kNm, 3),
            "d_mm": effective_depth_mm,
            "stem_thickness_mm": stem_thickness_mm,
            "is_adequate": is_adequate,
            "status": "ok" if is_adequate else "flexural_fail",
            "bar_recommendation": f"Use {best_bar} @ {best_spacing:.0f} mm spacing. / ใช้ {best_bar} @ {best_spacing:.0f} มม.",
            "recommendation": (
                f"Stem flexure: φMn={phi_Mn_kNm:.3f} kN·m {'≥' if is_adequate else '<'} Mu={Mu_kNm:.3f} kN·m. "
                f"{'Reinforcement adequate.' if is_adequate else 'Increase stem thickness or steel. / เพิ่มความหนาหรือเหล็กเสริม'}"
            ),
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Drainage Requirements
    # ──────────────────────────────────────────────────────────────────────────

    def drainage_requirements(self, H_m: float) -> Dict[str, object]:
        """Generate drainage requirements for the retaining wall.

        ข้อกำหนดการระบายน้ำหลังกำแพงกันดิน

        Requirements:
            - Weep holes at 1.5-3.0 m horizontal and vertical spacing (typically 2.0 m)
            - Weep hole diameter: minimum 75 mm (PVC pipe)
            - Granular drainage blanket (gravel): 300-500 mm thick
            - Filter fabric / geotextile on all soil sides of drain
            - Continuous perforated drain pipe at base (100 mm Ø)
            - Slope drain pipe at ≥ 1% gradient to outlet

        Args:
            H_m: Height of retained soil / ความสูงดินที่ถม (m)

        Returns:
            Dictionary with drainage design parameters
        """
        n_rows = max(1, math.ceil(H_m / 2.0))

        return {
            "weep_hole_spacing_m": 2.0,
            "weep_hole_diameter_mm": 75.0,
            "n_weep_rows": n_rows,
            "drain_blanket_thickness_mm": 400.0,
            "filter_fabric": True,
            "perforated_pipe_diameter_mm": 100.0,
            "pipe_slope_percent": 1.0,
            "summary": (
                f"Drainage: Weep holes Ø75 mm at 2.0×2.0 m ({n_rows} rows), "
                f"400 mm gravel blanket behind wall with geotextile filter fabric, "
                f"perforated drain pipe Ø100 mm at base with 1% slope. / "
                f"การระบายน้ำ: รูระบาย Ø75 มม. @ 2.0×2.0 ม. ({n_rows} แถว), "
                f"กรวดกรอง 400 มม. พร้อมผ้าใยสังเคราะห์, ท่อระบายน้ำ Ø100 มม."
            ),
        }
