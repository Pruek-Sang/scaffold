"""Spread Footing Design per ACI 318-19.

การออกแบบฐานแผ่คอนกรีตเสริมเหล็ก ตามมาตรฐาน ACI 318-19

Used when soil bearing capacity is sufficient (q_allowable > 100 kPa).
For Bangkok soft clay, pile foundations are preferred over spread footings.

References:
    ACI 318-19 Chapter 13 — Footings
    ACI 318-19 Chapter 22 — Shear (one-way & two-way)
    ACI 318-19 Chapter 9 — Flexure
    วสท. 1008 — มาตรฐานการออกแบบอาคารคอนกรีตเสริมเหล็ก
"""

from __future__ import annotations

import math
from typing import Dict


class SpreadFooting:
    """Spread Footing Design per ACI 318-19.

    ออกแบบฐานแผ่คอนกรีตเสริมเหล็ก (ฐานรากตื้น) สำหรับอาคารทั่วไป
    คำนวณขนาดฐานราก ตรวจสอบแรงเฉิน และออกแบบเหล็กเสริม
    """

    PHI_FLEXURE: float = 0.9
    """φ = 0.9 for flexure (ACI 21.2.1)"""

    PHI_SHEAR: float = 0.75
    """φ = 0.75 for shear (ACI 21.2.1)"""

    PHI_BEARING: float = 0.65
    """φ = 0.65 for bearing on concrete (ACI 21.2.1)"""

    LAMBDA: float = 1.0
    """λ = 1.0 for normal weight concrete (ACI 19.2.1.1)"""

    def __init__(self, f_c: float = 24.0, fy: float = 400.0, q_allowable_kPa: float = 100.0) -> None:
        """Initialize spread footing design with material and soil properties.

        กำหนดกำลังวัสดุและกำลังรับน้ำหนักของดินสำหรับออกแบบฐานแผ่

        Args:
            f_c: Concrete compressive strength / กำลังอัดคอนกรีต (MPa)
                 Typical Thai values: 18, 21, 24, 28, 32, 35 MPa
            fy: Steel yield strength / กำลังครากเหล็กเสริม (MPa)
                SD30=300, SD40=400, SD50=500 MPa
            q_allowable_kPa: Allowable soil bearing capacity / กำลังรับน้ำหนักของดินที่ยอมให้ (kPa)
                             Typical Bangkok: 80-120 kPa (stiff clay)
        """
        self.f_c = f_c
        self.fy = fy
        self.q_allowable_kPa = q_allowable_kPa

    # ──────────────────────────────────────────────────────────────────────────
    #  Footing Sizing
    # ──────────────────────────────────────────────────────────────────────────

    def size_footing(
        self,
        column_load_kN: float,
        column_width_mm: float,
        column_depth_mm: float,
        soil_unit_weight_kN_m3: float = 18.0,
        footing_thickness_mm: float = 400.0,
        depth_below_grade_m: float = 1.5,
    ) -> Dict[str, object]:
        """Calculate required footing dimensions based on service loads.

        คำนวณขนาดฐานรากที่ต้องการจากน้ำหนักบรรทุกใช้งาน

        Formulas:
            q_net = q_allowable - γ_soil × D_f - γ_concrete × h_footing
            A_required = P_service / q_net
            Square footing: B = √A_required,  L = B
            Rectangular: L = A_required / B,  ensure L ≥ B

        Args:
            column_load_kN: Service (unfactored) column load / น้ำหนักเสาใช้งาน (kN)
            column_width_mm: Column width parallel to footing width / ความกว้างเสา (mm)
            column_depth_mm: Column depth parallel to footing length / ความลึกเสา (mm)
            soil_unit_weight_kN_m3: Unit weight of soil above footing / หน่วยน้ำหนักดิน (kN/m³)
                                    Default 18.0 kN/m³ (saturated clay ~20)
            footing_thickness_mm: Assumed footing thickness / ความหนาฐานราก (mm)
                                  Default 400 mm
            depth_below_grade_m: Depth from ground surface to footing base / ความลึกฐานราก (m)
                                 Default 1.5 m

        Returns:
            Dictionary with:
                - B_mm:            Footing width / ความกว้างฐานราก (mm)
                - L_mm:            Footing length / ความยาวฐานราก (mm)
                - area_m2:         Footing plan area (m²)
                - q_net_kPa:       Net allowable soil pressure (kPa)
                - contact_pressure_kPa: Actual contact pressure (kPa)
                - q_allowable_kPa: Given allowable bearing capacity
                - ratio:           L/B aspect ratio
                - is_adequate:     Whether contact pressure ≤ q_net
                - status:          Description / รายละเอียด
        """
        # Convert footing thickness to meters
        h_footing_m = footing_thickness_mm / 1000.0
        concrete_unit_wt = 24.0  # kN/m³

        # Net allowable soil pressure (ACI 13.3.1)
        # q_net = q_allowable - γ_soil × D_f - γ_concrete × h_footing
        overburden = soil_unit_weight_kN_m3 * depth_below_grade_m
        concrete_weight = concrete_unit_wt * h_footing_m
        q_net_kPa = self.q_allowable_kPa - overburden - concrete_weight

        if q_net_kPa <= 0:
            return {
                "B_mm": 0.0,
                "L_mm": 0.0,
                "area_m2": 0.0,
                "q_net_kPa": round(q_net_kPa, 2),
                "contact_pressure_kPa": 0.0,
                "q_allowable_kPa": self.q_allowable_kPa,
                "ratio": 0.0,
                "is_adequate": False,
                "status": (
                    f"Net allowable pressure ≤ 0 (q_net={q_net_kPa:.2f} kPa). "
                    f"Decrease depth or use deep foundation. / "
                    f"กำลังรับน้ำหนักสุทธิ ≤ 0 ต้องลดความลึกหรือใช้ฐานรากเสาเข็ม"
                ),
            }

        # Required area
        A_required_m2 = column_load_kN / q_net_kPa

        # Square footing (most common for columns)
        B_m = math.sqrt(A_required_m2)
        B_mm = math.ceil(B_m * 1000.0 / 50.0) * 50.0  # Round up to nearest 50 mm
        L_mm = B_mm  # Square by default

        # Ensure footing extends at least 150 mm beyond column face (ACI 13.2.5.1)
        min_projection = max(150.0, (B_mm - column_width_mm) / 2.0)
        if min_projection < 150.0:
            # Not enough projection — increase footing size
            B_mm = math.ceil((column_width_mm + 300.0) / 50.0) * 50.0
            L_mm = B_mm

        area_m2 = (B_mm / 1000.0) * (L_mm / 1000.0)
        contact_pressure_kPa = column_load_kN / area_m2
        ratio = L_mm / B_mm if B_mm > 0 else 1.0

        is_adequate: bool = contact_pressure_kPa <= q_net_kPa

        return {
            "B_mm": round(B_mm, 1),
            "L_mm": round(L_mm, 1),
            "area_m2": round(area_m2, 3),
            "q_net_kPa": round(q_net_kPa, 2),
            "contact_pressure_kPa": round(contact_pressure_kPa, 2),
            "q_allowable_kPa": self.q_allowable_kPa,
            "overburden_kPa": round(overburden, 2),
            "concrete_weight_kPa": round(concrete_weight, 2),
            "ratio": round(ratio, 3),
            "is_adequate": is_adequate,
            "status": (
                f"Footing {B_mm:.0f}×{L_mm:.0f} mm, "
                f"q_net={q_net_kPa:.2f} kPa, "
                f"contact={contact_pressure_kPa:.2f} kPa → "
                f"{'OK' if is_adequate else 'INADEQUATE — increase footing size'} / "
                f"ฐานแผ่ {B_mm:.0f}×{L_mm:.0f} มม."
            ),
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  One-Way (Beam) Shear
    # ──────────────────────────────────────────────────────────────────────────

    def check_one_way_shear(
        self,
        Vu_kN: float,
        B_mm: float,
        d_mm: float,
    ) -> Dict[str, object]:
        """Check one-way (beam) shear capacity per ACI 22.5.5.1.

        ตรวจสอบกำลังรับแรงเฉือนแบบทางเดียว (คาน) ตาม ACI 22.5.5.1

        Formula:
            φVc = 0.75 × 0.17 × λ × √f'c × B × d / 1000  (kN)

        Args:
            Vu_kN: Factored shear force at critical section / แรงเฉือนที่ใช้ในการออกแบบ (kN)
                   Critical section at distance d from column face
            B_mm:  Footing width perpendicular to critical section / ความกว้างฐานราก (mm)
            d_mm:  Effective depth to tension steel / ระยะประสิทธิผล (mm)

        Returns:
            Dictionary with:
                - phi_Vc:    Concrete shear capacity (kN)
                - Vc:        Nominal concrete shear (kN)
                - phi:       Strength reduction factor used
                - Vu:        Applied factored shear (kN)
                - d_mm:      Effective depth used
                - status:    'ok', 'shear_reinforcement_required', or 'section_fail'
                - is_adequate: Whether φVc ≥ Vu
        """
        phi = self.PHI_SHEAR
        lam = self.LAMBDA

        # Nominal concrete shear capacity (N)
        Vc_N = 0.17 * lam * math.sqrt(self.f_c) * B_mm * d_mm
        Vc_kN = Vc_N / 1e3
        phi_Vc_kN = phi * Vc_kN

        is_adequate: bool = phi_Vc_kN >= Vu_kN - 1e-6

        if is_adequate:
            status = "ok"
        elif phi_Vc_kN >= 0.5 * Vu_kN:
            status = "shear_reinforcement_required"
        else:
            status = "section_fail"

        return {
            "phi_Vc": round(phi_Vc_kN, 3),
            "Vc": round(Vc_kN, 3),
            "phi": phi,
            "Vu": round(Vu_kN, 3),
            "d_mm": d_mm,
            "B_mm": B_mm,
            "fc_MPa": self.f_c,
            "is_adequate": is_adequate,
            "status": status,
            "recommendation": (
                f"One-way shear: φVc={phi_Vc_kN:.3f} kN {'≥' if is_adequate else '<'} Vu={Vu_kN:.3f} kN. "
                f"{'OK — no shear reinforcement needed.' if is_adequate else 'INCREASE depth or concrete grade. / เพิ่มความลึกหรือกำลังคอนกรีต'}"
                if status != "section_fail"
                else (
                    f"Section FAILS shear. Increase depth or concrete grade significantly. / "
                    f"หน้าตัดไม่พอรับแรงเฉือน ต้องเพิ่มความลึกหรือกำลังคอนกรีต"
                )
            ),
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Two-Way (Punching) Shear
    # ──────────────────────────────────────────────────────────────────────────

    def check_two_way_shear(
        self,
        Vu_kN: float,
        column_w_mm: float,
        column_d_mm: float,
        d_mm: float,
    ) -> Dict[str, object]:
        """Check two-way (punching) shear capacity per ACI 22.6.5.

        ตรวจสอบกำลังรับแรงเฉือนแบบสองทาง (ทะลุ) ตาม ACI 22.6.5

        Formulas (ACI 22.6.5.2):
            bo = 2×(c1 + d) + 2×(c2 + d)   (perimeter of critical section, mm)
            βc = c_long / c_short           (aspect ratio of column)
            αs = 40 (interior), 30 (edge), 20 (corner)

            Vc = min of:
                (1)  0.33 × λ × √f'c × bo × d        (kN)
                (2)  (0.17 + 0.33/βc) × λ × √f'c × bo × d   (kN)
                (3)  0.083×(2 + αs×d/bo) × λ × √f'c × bo × d  (kN)

            φVc = 0.75 × Vc / 1000

        Args:
            Vu_kN:     Factored shear force for punching / แรงเฉือนทะลุที่ใช้ในการออกแบบ (kN)
            column_w_mm: Column width (shorter dimension) / ความกว้างเสา (มม.)
            column_d_mm: Column depth (longer dimension) / ความลึกเสา (มม.)
            d_mm:      Effective depth to tension steel / ระยะประสิทธิผล (mm)

        Returns:
            Dictionary with:
                - phi_Vc:       Design punching shear capacity (kN)
                - bo_mm:        Critical perimeter (mm)
                - beta_c:       Column aspect ratio
                - Vc_formula1:  Vc from 0.33λ√f'c×bo×d (kN)
                - Vc_formula2:  Vc from (0.17+0.33/βc)λ√f'c×bo×d (kN)
                - Vc_formula3:  Vc from 0.083(2+αs×d/bo)λ√f'c×bo×d (kN)
                - Vc_governing: Minimum of the three formulas (kN)
                - status:       'ok', 'section_fail'
                - is_adequate:  Whether φVc ≥ Vu
        """
        phi = self.PHI_SHEAR
        lam = self.LAMBDA

        # Longer and shorter column dimensions
        c_long = max(column_w_mm, column_d_mm)
        c_short = min(column_w_mm, column_d_mm)

        # Aspect ratio
        beta_c = c_long / c_short if c_short > 0 else 1.0

        # Critical perimeter (ACI 22.6.4.1)
        bo_mm = 2.0 * (c_long + d_mm) + 2.0 * (c_short + d_mm)

        # αs = 40 for interior column
        alpha_s = 40.0

        # Nominal shear stress term per ACI 22.6.5.2
        sqrt_fc = math.sqrt(self.f_c)
        vc_factor = lam * sqrt_fc * bo_mm * d_mm

        # Formula 1: 0.33 × λ × √f'c × bo × d
        Vc1_N = 0.33 * vc_factor

        # Formula 2: (0.17 + 0.33/βc) × λ × √f'c × bo × d
        Vc2_N = (0.17 + 0.33 / beta_c) * vc_factor

        # Formula 3: 0.083 × (2 + αs×d/bo) × λ × √f'c × bo × d
        Vc3_N = 0.083 * (2.0 + alpha_s * d_mm / bo_mm) * vc_factor

        # Governing Vc: minimum of the three
        Vc_governing_N = min(Vc1_N, Vc2_N, Vc3_N)
        Vc_governing_kN = Vc_governing_N / 1e3
        phi_Vc_kN = phi * Vc_governing_kN

        is_adequate: bool = phi_Vc_kN >= Vu_kN - 1e-6

        return {
            "phi_Vc": round(phi_Vc_kN, 3),
            "Vc_governing": round(Vc_governing_kN, 3),
            "bo_mm": round(bo_mm, 1),
            "beta_c": round(beta_c, 3),
            "Vc_formula1": round(Vc1_N / 1e3, 3),
            "Vc_formula2": round(Vc2_N / 1e3, 3),
            "Vc_formula3": round(Vc3_N / 1e3, 3),
            "phi": phi,
            "d_mm": d_mm,
            "c1_column_mm": c_long,
            "c2_column_mm": c_short,
            "Vu": round(Vu_kN, 3),
            "is_adequate": is_adequate,
            "status": "ok" if is_adequate else "section_fail",
            "recommendation": (
                f"Two-way shear: φVc={phi_Vc_kN:.3f} kN {'≥' if is_adequate else '<'} Vu={Vu_kN:.3f} kN. "
                f"{'OK — punching shear adequate.' if is_adequate else 'INCREASE footing thickness. / เพิ่มความหนาฐานราก'}"
            ),
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Flexural Reinforcement
    # ──────────────────────────────────────────────────────────────────────────

    def flexural_reinforcement(
        self,
        Mu_kNm: float,
        B_mm: float,
        d_mm: float,
    ) -> Dict[str, object]:
        """Calculate bottom flexural reinforcement for footing per ACI 318-19.

        คำนวณเหล็กเสริมรับแรงดัดด้านล่างของฐานราก

        Formula (same as beam flexure):
            Same quadratic-solved approach as BeamDesign.calculate_steel_area.
            Uses φ=0.9, rectangular section width = B_mm.

        Args:
            Mu_kNm: Design moment at column face / โมเมนต์ดัดที่หน้าสัมผัสเสา (kN·m)
                    Typical: Mu = q_u × (B - c_width)² × L / 8  (cantilever action)
            B_mm:   Footing width (as the flexural section width) / ความกว้างฐานราก (mm)
            d_mm:   Effective depth to bottom reinforcement / ระยะประสิทธิผล (mm)

        Returns:
            Dictionary with:
                - As_req:        Required steel area (mm²) / พื้นที่เหล็กที่ต้องการ
                - As_min:        Minimum steel area (mm²) / พื้นที่เหล็กขั้นต่ำ
                - As_max:        Maximum steel area (mm²) / พื้นที่เหล็กสูงสุด
                - rho:           Reinforcement ratio / อัตราส่วนเหล็กเสริม
                - a:             Depth of equivalent stress block (mm) / ความลึกบล็อกเค้น
                - phi_Mn:        Design moment capacity (kN·m) / กำลังรับโมเมนต์ออกแบบ
                - is_adequate:   Whether As_req meets code limits and φMn ≥ Mu
        """
        phi = self.PHI_FLEXURE
        fc = self.f_c
        fy = self.fy

        # Convert Mu from kN·m to N·mm
        Mu_Nmm = Mu_kNm * 1e6

        # Minimum reinforcement ratio for footings (ACI 13.3.2.1 / 9.6.1.2)
        rho_min = max(0.25 * math.sqrt(fc) / fy, 1.4 / fy)

        # Maximum for tension-controlled (same as beam)
        beta1 = 0.85 if fc <= 28.0 else max(0.85 - 0.05 * (fc - 28.0) / 7.0, 0.65)
        rho_max = 0.85 * beta1 * fc / fy * (0.003 / (0.003 + 0.005))

        # Solve quadratic:  Mu = φ × As × fy × (d - As×fy/(1.7×fc×B))
        A_coeff = -phi * fy * fy / (1.7 * fc * B_mm)
        B_coeff = phi * fy * d_mm
        C_coeff = -Mu_Nmm

        discriminant = B_coeff * B_coeff - 4.0 * A_coeff * C_coeff

        if discriminant < 0:
            rho = rho_max
            As_req = rho * B_mm * d_mm
        else:
            As_req = (-B_coeff + math.sqrt(discriminant)) / (2.0 * A_coeff)
            if As_req < 0:
                As_req = rho_min * B_mm * d_mm
            rho = As_req / (B_mm * d_mm)

        As_min = rho_min * B_mm * d_mm
        As_max = rho_max * B_mm * d_mm

        if As_req < As_min:
            As_req = As_min
            rho = As_req / (B_mm * d_mm)

        if As_req > As_max:
            As_req = As_max
            rho = As_req / (B_mm * d_mm)

        # Depth of equivalent stress block
        a = As_req * fy / (0.85 * fc * B_mm)

        # Design moment capacity
        phi_Mn_Nmm = phi * As_req * fy * (d_mm - a / 2.0)
        phi_Mn_kNm = phi_Mn_Nmm / 1e6

        is_adequate: bool = (
            As_req >= As_min - 1e-6
            and As_req <= As_max + 1e-6
            and phi_Mn_kNm >= Mu_kNm - 1e-6
        )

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
            "is_adequate": is_adequate,
            "recommendation": (
                f"As_req={As_req:.1f} mm², use DB12@{(B_mm / (As_req / 113.1)):.0f} mm spacing. / "
                f"ใช้เหล็ก DB12 @ {(B_mm / (As_req / 113.1)):.0f} มม."
                if is_adequate
                else "Reinforcement inadequate. Increase section or steel grade. / เพิ่มหน้าตัดหรือเกรดเหล็ก"
            ),
        }

    # ──────────────────────────────────────────────────────────────────────────
    #  Bearing Check
    # ──────────────────────────────────────────────────────────────────────────

    def check_bearing(
        self,
        column_load_kN: float,
        A1_mm2: float,
        A2_mm2: float,
    ) -> Dict[str, object]:
        """Check column bearing on footing per ACI 22.8.3.

        ตรวจสอบกำลังรับแรงกดที่หน้าสัมผัสระหว่างเสากับฐานราก

        Formula (ACI 22.8.3.2):
            φPn = 0.65 × 0.85 × f'c × A1 × sqrt(A2/A1)
            φPn ≤ 0.65 × 1.7 × f'c × A1

        Where:
            A1 = Loaded area (column cross-section) / พื้นที่รับแรงกด (mm²)
            A2 = Maximum area of supporting surface geometrically similar to A1 (mm²)
                 Typically the footing area, but limited to (B × L)

        Args:
            column_load_kN: Factored column load / แรงอัดเสาที่ใช้ในการออกแบบ (kN)
            A1_mm2:         Loaded area / พื้นที่รับแรงกด (mm²)
            A2_mm2:         Maximum supporting surface area / พื้นที่รองรับสูงสุด (mm²)

        Returns:
            Dictionary with:
                - phi_Pn:        Design bearing strength (kN)
                - Pn_nominal:    Nominal bearing strength (kN)
                - sqrt_A2_A1:    √(A2/A1)
                - phi_Pn_max:    Upper limit 1.7×f'c×A1×φ (kN)
                - bearing_ratio: A2/A1
                - status:        'ok' or 'bearing_fail'
                - is_adequate:   Whether φPn ≥ column load
        """
        phi = self.PHI_BEARING
        fc = self.f_c

        # Convert column load to N
        Pu_N = column_load_kN * 1e3

        # sqrt(A2/A1) — limited to 2 per ACI 22.8.3.2
        sqrt_ratio = math.sqrt(A2_mm2 / A1_mm2) if A1_mm2 > 0 else 1.0
        sqrt_ratio = min(sqrt_ratio, 2.0)

        # Nominal bearing strength (N)
        Pn_N = 0.85 * fc * A1_mm2 * sqrt_ratio
        Pn_kN = Pn_N / 1e3

        # Upper limit: 1.7 × f'c × A1 (ACI 22.8.3.2)
        Pn_max_N = 1.7 * fc * A1_mm2
        Pn_max_kN = Pn_max_N / 1e3

        # Governing strength
        Pn_governing_kN = min(Pn_kN, Pn_max_kN)
        phi_Pn_kN = phi * Pn_governing_kN

        is_adequate: bool = phi_Pn_kN >= column_load_kN - 1e-6

        return {
            "phi_Pn": round(phi_Pn_kN, 3),
            "Pn_nominal": round(Pn_governing_kN, 3),
            "sqrt_A2_A1": round(sqrt_ratio, 3),
            "A2_over_A1": round(A2_mm2 / A1_mm2 if A1_mm2 > 0 else 0.0, 2),
            "phi_Pn_max": round(phi * Pn_max_kN, 3),
            "phi": phi,
            "column_load_kN": column_load_kN,
            "A1_mm2": A1_mm2,
            "A2_mm2": A2_mm2,
            "is_adequate": is_adequate,
            "status": "ok" if is_adequate else "bearing_fail",
            "recommendation": (
                f"Bearing: φPn={phi_Pn_kN:.3f} kN {'≥' if is_adequate else '<'} Pu={column_load_kN:.3f} kN. "
                f"{'OK — no dowels needed.' if is_adequate else 'Increase concrete grade or provide dowels. / เพิ่มกำลังคอนกรีตหรือใส่เหล็กเดือย'}"
            ),
        }
